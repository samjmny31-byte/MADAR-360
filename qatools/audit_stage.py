"""Offline preflight. No names, financial values or account credentials in output."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

WIDTH = {'students':10, 'roles':7, 'courses':9}


def inspect(path, details=False):
    result = {'release_allowed':False, 'tables':{}}
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN')
        if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise ValueError('Database integrity check failed')
        for table, width in WIDTH.items():
            if db.execute("SELECT type FROM sqlite_master WHERE name=?", (table,)).fetchone() != ('table',):
                raise ValueError('Missing staging table')
            groups = defaultdict(list)
            duplicate = defaultdict(list)
            count = 0
            for rid, raw, active in db.execute(f'SELECT id,payload,active FROM {table} ORDER BY id'):
                if type(rid) is not int or rid <= 0 or active != 0:
                    raise ValueError('Unexpected staging state')
                row = json.loads(raw)
                if not isinstance(row, list) or len(row)!=width or any(isinstance(v,(dict,list)) for v in row):
                    raise ValueError('Invalid record shape')
                count += 1
                if table == 'students':
                    code = str(row[7] or '').strip()
                    if code:
                        duplicate[code].append(rid)
                    reason = {'أكثر من قيد جرد':'multiple_records',
                              'تخصص مختلف أو غير محدد':'program_conflict',
                              'رقم المصدر من خانة واحدة':'source_id_conflict',
                              'لا تطابق برقم صالح':'no_valid_match'}.get(row[6],'manual_review')
                    if row[6]=='مرشح للمراجعة' and re.fullmatch('20[0-9]{7}',code) and row[8]:
                        reason='candidate_only'
                    groups[reason].append(rid)
                    if row[9]!='مطابق':
                        groups['financial_join_review'].append(rid)
                elif table=='roles':
                    if row[0]:
                        duplicate[str(row[0])].append(rid)
                    match = {'توافق الرمز والمسمى':'await_authorization',
                             'غائب عن كشف التكليفات':'missing_assignment'}.get(row[5],'binding_review')
                    groups[match if row[0] else 'binding_review'].append(rid)
                else:
                    code = re.sub(r'[.\s]+','',str(row[4] or '').upper())
                    if code:
                        duplicate[(row[0],row[1],code)].append(rid)
                    if row[2]=='امتياز':
                        groups['internship_review'].append(rid)
                    elif not code or not re.fullmatch('[1-9][0-9]*',str(row[7])):
                        groups['missing_code_or_credits'].append(rid)
                    elif row[8]!='للمراجعة':
                        groups['source_review'].append(rid)
                    else:
                        groups['await_curriculum_approval'].append(rid)
            if not count:
                raise ValueError('Empty staging table')
            for ids in duplicate.values():
                if len(ids)>1:
                    groups['duplicate_key'].extend(ids)
            data={'total':count, 'counts':{k:len(v) for k,v in sorted(groups.items())}}
            if details:
                data['local_row_ids']=dict(groups)
            result['tables'][table]=data
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database')
    parser.add_argument('--details',action='store_true',help='include internal row IDs for local review only')
    args=parser.parse_args()
    try:
        print(json.dumps(inspect(args.database,args.details),indent=2))
    except (sqlite3.Error,ValueError,TypeError):
        parser.exit(2,'Invalid staging database. No changes made.\n')

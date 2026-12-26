// Runs only in an isolated copy of a synthetic preview, never against the hosted API.
async function exercise(name) {
  const by=id=>document.getElementById(id)
  const change=(id,idx=1)=>{
    const input=by(id)
    if (!input?.options[idx]) throw Error('option')
    input.selectedIndex=idx
    input.dispatchEvent(new Event('change',{bubbles:true}))
  }
  const enter=(id,value)=>{
    by(id).value=value
    by(id).dispatchEvent(new Event('input',{bubbles:true}))
  }
  const tick=()=>new Promise(done=>setTimeout(done,90))
  const text=id=>by(id).innerText
  const areas={'التفويض':'authority','نقل المسؤوليات':'transfer','العهد والأصول':'custody','الرواتب':'payroll','التقارير':'report'}
  if (areas[name]){
    const id=areas[name], before=text(id)
    change(name==='التفويض'?'demo-role':'role')
    if(name==='التقارير') by('refresh').click()
    await tick()
    return text(id).length>0 && text(id)!==before
  }
  if(name==='الحسابات'){
    enter('search','demo-dean')
    await tick()
    const names=[...document.querySelectorAll('table tbody tr')].filter(r=>r.offsetHeight>0)
    return names.length===1 && names[0].innerText.includes('demo-dean')
  }
  if(name==='القبول'){
    change('scenario')
    return text('decision').includes('محجوب')
  }
  if(name==='الأتمتة'){
    enter('title','متابعة دورية')
    enter('details','اختبار معاينة شهرية')
    by('create').click()
    await tick()
    return text('info').includes('إنشاء 3 مهام') && text('batches').includes('متابعة دورية')
  }
  if(name==='الأكاديميات'){
    change('previewRole')
    await tick()
    return by('makeup').offsetHeight>0 && by('section').options.length===1
  }
  return false
}

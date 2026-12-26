# استرداد الواجهة
نقطة ما قبل التعديل هي backup/gold-361a012 عند 361a012c472457aad74de7b25961a1212c78239e. تحقق من أن شجرة العمل نظيفة ثم أنشئ فرع تصحيح. لاستعادة المظهر وحده بعد مراجعة الفرق نفّذ
```sh
git fetch origin
git restore --source=origin/backup/gold-361a012 -- index.html server/madar-glass.css
git diff --check
python qatools/test_ui.py index.html --static-only
```
راجع أي تغييرات أحدث في الملفين قبل الدمج. أنشئ التزامًا جديدًا وراجع النشرين. لا تعد كتابة سجل main. هذا الإجراء لا يستعيد قاعدة البيانات ولا يغيّر أسرارها.

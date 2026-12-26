## فحص المهارات في 26 ديسمبر 2026

شمل الفحص 259 مدخلًا أعادها فهرس الجلسة، ومسارات ملفات `SKILL.md` في مساحة العمل وبيئة Codex. هذه لقطة لبيئة التطوير المتاحة، ولا تصف تثبيتات جهاز Windows.

| المهمة | الاختيار المتاح | معيار التحقق |
|---|---|---|
| مراجعة الواجهات | أدوات تدقيق تصميم المنتجات | مقارنة محاذاة العناوين والحقول والأزرار في اتجاهي الكتابة |
| فحص التفاعل | موصل المتصفح | تشغيل إجراء داخل التبويب وفحص النتيجة المرئية |
| توثيق خطوات متكررة | أداة إنشاء المهارات | مراجعة ملف التعليمات وتشغيل الاختبار المرتبط به |
| نشر الخادم | أدوات Render | مطابقة معرّف الإصدار ثم فحص واجهة الخدمة |

لم تظهر بالأسماء المطلوبة مهارات Superpowers وContext Mode وPlannotator وFind Skills وLast30Days وAwesome Design MD. لا يثبت اكتشاف البدائل تشغيلها. يحدد تقرير الاختبار ما استُخدم في كل إصدار.

### اختيار المهارات في الجلسات اللاحقة

1. حدّد نطاق التغيير والاختبار الذي سيبرهن نجاحه، وراجع المهارات المحلية المتصلة به.
2. افحص الفهرس المتاح وقت التنفيذ. لا تعتمد على هذا السجل وحده.
3. قبل تثبيت مهارة خارجية، راجع المصدر والترخيص والإصدار والتبعيات والسكربتات والاتصالات الخارجية، وتحقق من عدم تكرار وظيفة قائمة.
4. اختبرها ببيانات اصطناعية في مساحة معزولة. سجل نتيجة التشغيل الفعلية، وأوقف استخدامها إذا طلبت صلاحيات لا تحتاجها المهمة.
# مراجعة مهارات تطوير مدار 360

26 ديسمبر 2026 · اكتشاف ومراجعة مصادر فقط

بحثنا في فهرس Skills.sh وقارنّا المرشحين بمستودعاتهم. لم نثبت أي حزمة أو نشغّل شيفرة خارجية. تصف نتائج الفحص أدناه ما عرضه الفهرس عند المراجعة، وقد تختلف عند اختيار إصدار آخر. اجتياز الفحص الآلي لا يضمن الأمان. ترخيص المستودع لا يغني عن التحقق من رخصة الملفات المضمّنة في الإصدار المختار.

## المرشحون الأقرب

| المهارة والمصدر | الرخصة والفحص المعروضان | القرار |
|---|---|---|
| [اكتشاف المهارات](https://www.skills.sh/vercel-labs/skills/find-skills) · [Vercel](https://github.com/vercel-labs/skills) | MIT، نجح فحصان وأظهر Snyk نتيجة Fail | نكتفي بالبحث اليدوي إلى حين مراجعة سبب الإخفاق في إصدار محدد |
| [الاختبار قبل التنفيذ](https://www.skills.sh/obra/superpowers/test-driven-development) · [Superpowers](https://github.com/obra/superpowers) | MIT، اجتاز الفحوص الثلاثة المعروضة | مناسب لاختبارات انحدار الواجهات دون إضافة إطار برمجي |
| [مراجعة الواجهات](https://www.skills.sh/vercel-labs/agent-skills/web-design-guidelines) · [Vercel](https://github.com/vercel-labs/agent-skills) | الرخصة غير محسومة، اجتاز الفحوص الثلاثة | مراجعة الإتاحة والتنقل بلوحة المفاتيح، مع اختبارات مستقلة لاتجاه العربية |
| [Rust](https://www.skills.sh/apollographql/skills/rust-best-practices) · [Apollo](https://github.com/apollographql/skills) | MIT، اجتاز الفحوص الثلاثة | مناسب عند تعديل حزمة Rust فعلية، مع مراعاة اختلاف اصطلاحات Apollo |
| [PostgreSQL](https://www.skills.sh/supabase/agent-skills/supabase-postgres-best-practices) · [Supabase](https://github.com/supabase/agent-skills) | MIT، نجح فحصان وأظهر Snyk نتيجة Warn | تجنب تكرار التكامل المتاح. لا تُطبَّق تعليماته على SQLite مباشرة |

## نتائج إضافية غير معتمدة للتثبيت

- الواجهات تشمل [اتجاه RTL](https://www.skills.sh/almasumdev/awesome-mobile-accessibility-agent-skills/rtl-support) و[الإتاحة](https://www.skills.sh/khasky/awesome-agent-skills/accessibility-audit) و[الأداء](https://www.skills.sh/motiondivision/ai-kit/performance-audit). يلزم فحص ملاءمة مهارات الهاتف للويب.
- تطبيق سطح المكتب يشمل [Tauri](https://www.skills.sh/smithery/ai/tauri-v2) و[TypeScript](https://www.skills.sh/tyler-r-kendrick/agent-skills/typescript) و[React](https://www.skills.sh/vercel-labs/agent-skills/vercel-react-best-practices). لا يستدعي تنسيق الواجهات نقل المشروع إلى هذه التقنيات.
- الخادم يشمل [اختبارات Python](https://www.skills.sh/ahgraber/skills/python-testing) و[تصميم API](https://www.skills.sh/proyecto26/system-design-skills/api-design) و[SQL](https://www.skills.sh/leoyeai/agent-master-skills/sql-toolkit). يلزم إثبات التوافق مع SQLite قبل الاستعمال.
- التشغيل يشمل [الممارسات الأمنية](https://www.skills.sh/mindrally/skills/security-best-practices) و[DevOps](https://www.skills.sh/hainamchung/agent-assistant/devops) و[التوثيق](https://www.skills.sh/nilecui/skillsbase/writing-documentation). رخص هذه المجموعة ومحتوياتها لم تُراجع بالكامل.
- استُبعد [مرشح ERPNext](https://www.skills.sh/membranedev/application-skills/erpnext) للحفاظ على استقلال مدار.

قبل أي تثبيت، راجع النسخة المحددة والترخيص والتبعيات واتصالات الشبكة وأوامر التثبيت والخطافات. اختبر ببيانات اصطناعية في مساحة معزولة وقارن النتائج بالأدوات المتاحة. لا ترسل بيانات الكلية أو ملفات الإعدادات إلى الفهرس.

## المهارات الداخلية
- madar-layout لمراجعة الاتجاه والمقاسات وإجراء فحص التبويبات.
- madar-release لمطابقة نقطة الرجوع وملفات النشر والتأكد من حالة الخادم.

توجد التعليمات في .agents/skills. تم فحص بنية الملفين وتنفيذ إجراءات الفحص المتاحة، دون الادعاء بتفعيل تلقائي على جهاز Windows.

### مراجعة Windows
وُجدت ملفات using-superpowers وverification-before-completion وtest-driven-development وfind-skills وlast30days وأدوات مراجعة Plannotator. استُخدم مبدأ التحقق قبل إعلان الإنجاز. البحث في فهرس المهارات للاطلاع فقط، ولا يثبت اعتماد أي حزمة. لم يُعثر على Awesome Design MD في مجلدي المهارات المفحوصين.

### Awesome DESIGN.md
أضيفت مهارة محلية في .agents/skills/awesome-design-md وفق بنية المراجعة المنشورة من VoltAgent بترخيص MIT. لم تُستورد حزم تنفيذية.

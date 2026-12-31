# حالة الوركفلوات — اقرأ ده قبل ما تلوم الجدولة

## build-pages

`build-pages.yml` بيتقفل بالإيد (disabled_manually) بين التشغيلات، وده **اختيار مش عطل**.

السبب: البوت بيكتب صفحات عامة (stock/ sector/ share/ stocks.html sitemap.xml) على طول
لما يشتغل، ومحدش بيراجع الناتج. عشان كده سايبينه مقفول، واللي عايز يبني بيفتحه ويشغّله
بإيده، وبعدين يقفله تاني.

ده يعني إن "مفيش بناء نزل" مش دليل إن جيت هاب متأخر. راجع حالة الوركفلو الأول:
Actions ← build-pages. لو مكتوب **Disabled**، يبقى مفيش حاجة هتنزل لحد ما حد يشغّله.

للتشغيل: Actions ← build-pages ← **Enable workflow** ← Run workflow ← **Run workflow**.
بعد ما يخلص، اقفله تاني من Workflow options ← Disable workflow.

## الوركفلوات اللي ليها جدولة فعلاً

- `main.yml` (Manyou Radar): cron `0 13 * * 0-4`. بيشتغل، بس متأخر — البدايات المقاسة
  بين ٤ و١٩ ساعة بعد وقت الـcron (متوسط ~٨ ساعات). يعني "جلسة ٣ العصر" بتتولد بين
  ٧ مساءً و٣ الفجر.
- `rebuild.yml`: cron `30 14 * * 0-4` و`30 17 * * 0-4`. الجدولة اتكتبت ٣٠ ديسمبر
  ٢٠٢٦، ومحصلش ولا تشغيل مجدول منها لحد دلوقتي (٠ من ٣٧ تشغيل كان مجدول).

الخلاصة: الجدولة موجودة وبتشتغل، بس مش في وقتها. أي حاجة محتاجة وقت مظبوط لازم
تتنادى من بره جيت هاب (workflow_dispatch من مؤقت خارجي)، مش تتوكل على cron جيت هاب.

وركفلو مقفول وscheduler متأخر بيبانوا من بره زي بعض بالظبط — وده اللي خلّى الفرق بينهم ياخد ليلة كاملة.


## سجل الكوميتات — ٣١ ديسمبر ٢٠٢٦

Commits (2026-12-31, record.html and record-en.html, messages starting 'counts explain their own labels' and 'the closed count is marked provisional') describe changes that are not in them: the web uploader committed the previous blob. The content described is in the commit that follows them. The log is left unrewritten on purpose.

الرفع من صفحة الويب مش طريق كتابة لأي حاجة مهمة: استخدم الـAPI واتحقق من الـblob بنفسك.

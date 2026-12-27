# Drive-test analyst

An Agent Skill for Claude, and a plain Python script, that read a mobile-network drive test made with a phone and write a report in English and Arabic.

[العربية](#العربية)

## What it does

- 4G coverage and quality against targets you can change
- Handovers, ping-pong and PCI conflicts seen by the phone
- With an RRC capture: tells a real handover from a new connection or an idle reselection, leaves out the messages of the phone's second SIM, and says when and why 5G NSA left
- Judges BLER only while data flows, and says "no verdict" when the data is not enough

It runs on your computer. Nothing is uploaded by the script, and no position, site name or subscriber identity is written in the report. When you use it through an AI assistant, that assistant sees the files you give it.

## Use

```
python3 -I scripts/analyze.py examples/sample_drive.csv --out examples
python3 -I scripts/analyze.py drive.csv --pcap drive_rrc.pcap --out reports
```

Python 3.9 or later. No package to install. The capture needs `tshark` (Wireshark).

As a skill: copy this folder to `~/.claude/skills/drive-test-analyst`, then ask "read this drive test".

## Limits

- Tested with NetMon recordings from three phones. Other tools: use `--map` (see `references/columns.md`).
- 4G and 5G NSA. No 5G SA, no 3G analysis.
- One phone is not a scanner. The findings are hypotheses to check with network data.

The sample is invented: no real network, place or cell.

## Author

BEDIAF AHMED, field-test engineer, maker of [NetMon](https://netmondz.com), the Android app that records these files. MIT licence.

---

<div dir="rtl">

## العربية

مهارة لـ Claude، وهي أيضًا سكريبت Python عادي، تقرأ تسجيل اختبار قيادة أُجري بهاتف وتكتب تقريرًا بالإنجليزية والعربية.

### ماذا تفعل

- تغطية 4G وجودتها مقارنةً بأهداف يمكنك تغييرها
- عمليات handover وحالات ping-pong وتعارضات PCI التي رآها الهاتف
- مع التقاط RRC: تميّز بين handover الحقيقي وفتح اتصال جديد وإعادة الاختيار في وضع الخمول، وتستبعد رسائل الشريحة الثانية في الهاتف، وتذكر متى خرجت 5G NSA ولماذا
- لا تحكم على BLER إلا أثناء تدفّق البيانات، وتقول «دون حكم» حين لا تكفي البيانات

تعمل على حاسوبك. لا يرفع السكريبت أي ملف، ولا يكتب في التقرير موقعًا ولا اسم برج ولا هوية مشترك. وإذا استعملتها عبر مساعد ذكاء اصطناعي، فإن هذا المساعد يرى الملفات التي تعطيه إياها.

### الحدود

- جُرّبت على تسجيلات NetMon من ثلاثة هواتف. لملفات الأدوات الأخرى استعمل `--map`.
- تشمل 4G و5G NSA، ولا تشمل 5G SA ولا تحليل 3G.
- الهاتف الواحد ليس scanner. النتائج فرضيات تُراجَع ببيانات الشبكة.

المثال المرفق مصنوع: لا شبكة ولا مكان ولا خلية حقيقية.

### المؤلف

بضياف أحمد، مهندس قياسات ميدانية، صاحب تطبيق [NetMon](https://netmondz.com) الذي يسجّل هذه الملفات. رخصة MIT.

</div>

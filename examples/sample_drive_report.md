# Drive-test report

sample_drive.csv

- **OK** Coverage: 100.0% of the 4G readings are at -100 dBm or better (target 90%).
- **OK** Quality: SINR is 5 dB or better in 92.4% of the readings (target 90%).
- **CHECK** PCI: 1 pair(s) with the same PCI mod 3 within 6 dB on the same carrier.
- **OK** 4G BLER while data flowed: 8.2% over 20 readings (link adaptation aims at about 10%).
- **CHECK** Internet: 1 cut(s) while the phone was recording, 24 s in all. The file does not say why.

## 4G coverage and quality

| Item | Value |
|---|---|
| RSRP: mean / 10th percentile / min / max (dBm) | -78.7 / -86 / -91 / -71 |
| RSRQ: mean (dB) | -9.5 |
| SINR: mean (dB), readings used | 16.1, 210 |
| Weakest reading | 10:02:41 · PCI 10 · -91 dBm |
| Most used cells (PCI/EARFCN: readings) | 10/1850: 83, 21/1850: 79, 13/1850: 48 |

## Mobility

Without a signalling capture a change of cell can be a handover, a reselection in idle or a new connection. These are not called handovers here.

| Item | Value |
|---|---|
| Changes of 4G cell | 4 |
| Quick returns to the cell left (within 10 s) | 1 |

## PCI conflicts seen by the phone

Readings that list a neighbour on the same carrier: 104 of 210. A phone does not report every neighbour, so an empty list does not prove a clean plan.

| Item | Value |
|---|---|
| PCI 10 / 13 · carrier 1850 | 28 readings, same PCI mod 3, neighbour at best +13 dB |

## 5G NSA

Why 5G came or left is not known without a signalling capture.

| Item | Value |
|---|---|
| Readings with a 5G cell | 52% |
| SS-RSRP: mean / min / max (dBm) | -96.8 / -107 / -87 |
| 5G shown 10:00:41 - 10:02:59 | 138 s, level -98 then -95 dBm |
| 5G shown 10:05:01 - 10:06:19 | 78 s, level -104 then -106 dBm |

## Internet

| Item | Value |
|---|---|
| Cut ending at 10:04:56 | 24 s |

## Speed tests

One phone at one moment: a low speed with a good signal can be the load of the cell, the backhaul or the test server.

| Item | Value |
|---|---|
| 10:02:11 | DL 48.2 · UL 11.6 Mbps · ping 41 ms |

## Limits of this report

One phone and one pass: repeat at another hour before asking for a change in the network.

The targets are working choices, not a standard. Replace them with those of your contract.

Positions, site names and subscriber identities are left out on purpose.


---

# تقرير اختبار القيادة

sample_drive.csv

- **سليم** التغطية: 100.0% من قراءات 4G عند -100 dBm أو أفضل (الهدف 90%).
- **سليم** الجودة: SINR عند 5 dB أو أفضل في 92.4% من القراءات (الهدف 90%).
- **للفحص** خطة PCI: عدد الأزواج التي يتساوى فيها PCI mod 3 ضمن 6 dB على الحامل نفسه: 1.
- **سليم** BLER في 4G أثناء تدفّق البيانات: 8.2% من 20 قراءة (يستهدف تكيّف الوصلة نحو 10%).
- **للفحص** الإنترنت: عدد الانقطاعات أثناء التسجيل 1، والمجموع 24 ث. لا يذكر الملف السبب.

## تغطية 4G وجودتها

| البند | القيمة |
|---|---|
| RSRP: المتوسط / المئين العاشر / الأدنى / الأقصى (dBm) | -78.7 / -86 / -91 / -71 |
| RSRQ: المتوسط (dB) | -9.5 |
| SINR: المتوسط (dB)، القراءات المستعملة | 16.1, 210 |
| أضعف قراءة | 10:02:41 · PCI 10 · -91 dBm |
| أكثر الخلايا استعمالًا (PCI/EARFCN: القراءات) | 10/1850: 83, 21/1850: 79, 13/1850: 48 |

## التنقّل

دون التقاط للرسائل قد يكون تغيير الخلية handover أو إعادة اختيار في وضع الخمول أو اتصالًا جديدًا. لذلك لا يسمّيها هذا التقرير handover.

| البند | القيمة |
|---|---|
| تغييرات خلية 4G | 4 |
| رجوع سريع إلى الخلية التي غودرت (خلال 10 ث) | 1 |

## تعارضات PCI التي رآها الهاتف

القراءات التي تذكر خلية مجاورة على الحامل نفسه: 104 من 210. لا يبلّغ الهاتف عن كل الخلايا المجاورة، فغيابها لا يثبت سلامة الخطة.

| البند | القيمة |
|---|---|
| PCI 10 / 13 · الحامل 1850 | القراءات: 28، تساوي PCI mod 3، أقصى فارق للمجاورة +13 dB |

## 5G NSA

لا يُعرف سبب دخول 5G أو خروجها دون التقاط للرسائل.

| البند | القيمة |
|---|---|
| القراءات مع خلية 5G | 52% |
| SS-RSRP: المتوسط / الأدنى / الأقصى (dBm) | -96.8 / -107 / -87 |
| ظهرت 5G 10:00:41 - 10:02:59 | المدة 138 ث، المستوى -98 ثم -95 dBm |
| ظهرت 5G 10:05:01 - 10:06:19 | المدة 78 ث، المستوى -104 ثم -106 dBm |

## الإنترنت

| البند | القيمة |
|---|---|
| انقطاع انتهى عند 10:04:56 | 24 s |

## اختبارات السرعة

هاتف واحد في لحظة واحدة: قد تعود السرعة المنخفضة مع إشارة جيدة إلى حمل الخلية أو وصلة الموقع أو خادم الاختبار.

| البند | القيمة |
|---|---|
| 10:02:11 | DL 48.2 · UL 11.6 Mbps · ping 41 ms |

## حدود هذا التقرير

هاتف واحد ومرور واحد: أعد القياس في ساعة أخرى قبل طلب تغيير في الشبكة.

الأهداف اختيارات عملية وليست معيارًا. استبدلها بأهداف عقدك.

استُبعدت المواقع وأسماء الأبراج وهويات المشتركين عمدًا.


---

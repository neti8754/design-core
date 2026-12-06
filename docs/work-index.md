# אינדקס העבודה הדינמי

`index.json` הוא אינדקס רכיבי **Design Core 1** שנוצר מקבצים קיימים. אינו אינדקס המקור הנעול. נקודת הייחוס היא `system.json` (כולל SHA של קובץ אינדקס המקור). אין להעתיק לכאן את 104 הרשומות המקוריות ואין להוסיף רשומות פיקטיביות.

## שימוש

- חפש ב־`index.json` לפי מזהה מלא, שם, מילות מפתח או מטרה. אם לא נמצא רכיב, בדוק את אינדקס המקור במקום להמציא מקור.
- התיקייה `components/<namespace>/<slug>/` היא יחידת העבודה. האינדקס מתעד רכיב רק אם קיימים `component.json` וקובץ חוזה בפועל. כל מימוש חייב לכלול מטא־דאטה, קוד ושטח בדיקות.
- קובץ האינדקס נגזר אוטומטית, לא נערך ידנית. יש להריץ build ואז check בכל שינוי ולשמור את המטא־דאטה, הקבצים והאינדקס באותו commit.
- עבור רשומות שמקורן במאגר הנעול, קרא את `index.json` מהקומיט המוגדר ב־`system.json` אל עותק זמני מחוץ למאגר העבודה. הכלי מאמת את SHA של Git blob, את עץ המקור, מזהה הרכיב ונתיב המפרט. אין לפנות בשום שלב לענף מקור משתנה.

```bash
python3 tools/work_index.py --source-index /path/to/pinned/source/index.json build
python3 tools/work_index.py --source-index /path/to/pinned/source/index.json check
python3 tools/work_index.py --source-index /path/to/pinned/source/index.json search button --platform react
python3 tools/work_index.py --source-index /path/to/pinned/source/index.json show openai/button
```

כאשר אין רשומות שמקורן במאגר הנעול, ניתן להשמיט את `--source-index`. הפקודות check/search/show משוות לאינדקס שנגזר מחדש, כך שלא מסתמכים בשקט על אינדקס מיושן.

## פורמט רישום רכיב

הדוגמאות הבאות הן תבניות בלבד, לא רכיבים קיימים ולא גרסאות מאושרות. ערכי הדוגמה מותאמים לאחר יצירת הקבצים בפועל.

```json
{
  "id": "openai/button",
  "name": "Button",
  "purpose": "Trigger an action",
  "keywords": ["button", "כפתור"],
  "status": "draft",
  "source": {
    "id": "openai/button",
    "commit": "e097b8b0b90ee882c86e51b5239434ce112008dc",
    "specificationPath": "specifications/openai/button.json"
  },
  "contract": {
    "version": "1.0.0",
    "path": "contract/specification.json"
  }
}
```

רכיב עצמאי משתמש במזהה `design-core/<slug>` ובערך `source: null`. גרסת החוזה מנוהלת בנפרד מהמימוש. סטטוסים מותרים במטא־דאטה: draft, validated, deprecated. אין לסמן validated לפני בדיקה בפועל.

## פורמט רישום מימוש

`implementations/<platform>/implementation.json` מכיל:

| שדה | ערך מחייב |
|---|---|
| componentId | מזהה הרכיב המלא |
| platform | מזהה הפלטפורמה, זהה לשם התיקייה |
| version | גרסת המימוש העצמאית |
| status | draft / validated / deprecated |
| entryPath | נתיב קיים יחסית לתיקיית המימוש, בתוך src/ |
| contractVersion | גרסת החוזה שעל פיה נבנה |
| contractRevision | SHA-256 של תוכן תיקיית החוזה |
| sourceCommit | קומיט המקור, או null לרכיב עצמאי |
| verification | במימוש validated: revision (טביעת src/ ו-tests/), command (פקודת בדיקה), evidence (נתיבים לקובצי תוצאות קיימים) |

את טביעות הקבצים מחשבים באמצעות:

```bash
python3 tools/work_index.py fingerprint components/openai/button/contract
python3 tools/work_index.py fingerprint components/openai/button/implementations/react/src components/openai/button/implementations/react/tests
```

מנגנון התיקונים פעיל: בחוזה ובמימוש שנבדקו נדרש שדה `corrections` הכולל revision ו-applied מתוך תוכנית התיקונים. במימוש, `verification.correctionEvidence` מקשר כל תיקון תקף לראיות בדיקה. ראו [מפרט התיקונים](corrections.md).

## סטטוסים מחושבים

- **draft** — מימוש או חוזה בעבודה; אין להשתמש בו כמימוש מאומת.
- **stale** — שינוי בחוזה, בקוד/בדיקות, או בתוכנית התיקונים התקפה; גם חוסר קבלה מתועדת או ראיות תיקון גורמים לסימון זה. יש לבנות מחדש או לבדוק.
- **deprecated** — הוצא משימוש.
- **validated** — חוזה ומימוש מסומנים כבדוקים, הטביעות והקבלות תואמות לתיקונים התקפים וקיימים נתיבי ראיות לכל תיקון. נדרשת בדיקת תוצאות הרצה בפועל; אין להסתמך על הסטטוס לבדו.

הכלי אינו מריץ את בדיקות המימוש ואינו מוכיח שהן עברו. שדה buildReceiptStatus מסמן אם קיימת קבלה והטביעה שלה תואמת; זו אינה בדיקת הכיסוי המלאה. לקבלת החלטת שימוש חוזר נדרשת פקודת plan של [מנגנון הבנייה](component-build.md). בדיקת טביעות התיקונים אינה מחליפה הרצת בדיקות ובדיקת התאמה סמנטית. גרסאות ישנות נשמרות ב-Git; אין לייצר עותקים מיותרים באינדקס העדכני.

מנגנון האינדקס אינו משנה את מאגר המקור. האינדקס מתחיל ריק ומתרחב לפי רכיבים אמיתיים.

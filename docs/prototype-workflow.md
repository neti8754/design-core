# ניהול אבות־טיפוס — Design Core 1

כל אב־טיפוס הוא ממשק React אינטראקטיבי **במאגר הפרויקט**. Design Core מספק כלי ניהול, רכיבים ומסגרת סימולציה בלבד. מאגר המקור הנעול אינו משתנה. אישור אב־טיפוס אינו אישור לבנות את האפליקציה האמיתית.

## 1. יצירת סביבת עבודה

כלי הניהול רץ מתוך עותק נפרד של Design Core, עם נתיב מפורש לשורש מאגר Git של הפרויקט. הוא אינו יוצר או משנה פרויקט ללא נתיב זה, ואינו פועל במאגר Design Core או במאגר המקור. לפני תחילת עבודה יש לסנכרן את ענפי ותגי הפרויקט מ-GitHub כדי לזהות גרסאות שכבר קיימות. יש לבדוק את קומיטי התלות מול המאגרים בפועל; הכלי מאמת מבנה ותצורת pins אך אינו פונה לרשת.

```bash
python3 tools/prototype.py --project /path/to/project init --name "Project name" --design-core-commit <exact-commit>
```

ניתן להוסיף `--simulation-commit <exact-commit>` אם המסגרת מגיעה מקומיט אחר. גרסת המסגרת ב-init נלקחת מחבילת הסימולציה של Design Core הנוכחי; התאמתה לקומיט המסגרת בפועל מחויבת בסקירת התלויות. אין לטעון לגרסה משוחררת כשמשתמשים בקומיט עבודה.

```text
project/
  prototype/
    manifest.json
    connections.json
    package.json
    package-lock.json
    src/
    mock/
    simulation/
      bindings.json
    tests/
    evidence/
```

init יוצר רק תשתית ריקה, לא מסכים או נתוני דמה פיקטיביים. בונים את React ואת כל הרכיבים והתלויות הנדרשים בפועל (לפי [מנגנון בניית רכיבים](component-build.md)), כולל נקודת הרצה מקומית בדפדפן, תסריטי בדיקה, גרסת סימולציה מדויקת ותיעוד חיבורים. רכיבי UI ופעולות ממשק מופרדים ממתאמי הדמה. תלויות הנדרשות לשחזור חייבות להיות נעוצות ב-lockfile או להישמר בקובצי הפרויקט (לא נתיבי מחשב זמניים). אם משתמשים בעותק של ספרייה מקומית, יש לשמור אותו וייחוסו במאגר הפרויקט או להשתמש בתלות מקובעת שניתן לאחזר.

manifest.json מתעד:
- version, status, base (גרסה וקומיט מאושרים קודמים), change ו-approval.
- dependencies: Design Core Source 1 הנעול, ארכיטקטורת Design Core 1 והקומיט של כלי העבודה, מספר גרסה וקומיט של הסימולציה, וכל רכיב React שנעשה בו שימוש (id, platform, contractVersion, implementationVersion, commit, sourceCommit ו-corrections במבנה receipt של כלי הרכיבים). יש לקבע את הקומיטים בפועל ולא להמציא רכיבים או תיקונים.
- entryPath: נקודת כניסה בקוד, למשל prototype/src/App.jsx.
- screens: לכל מסך id, name, states (כל המצבים הרלוונטיים), codeRefs (קבצים קיימים).
- flows: לכל תהליך id, name, steps ו-expected. רשימה ריקה רק כשאין תהליכים רלוונטיים.

## 2. מפרט החיבורים

כל נתון, כפתור, פעולה, הרשאה או חיבור מתועדים ב-connections.json. השדות מפרידים בין האופן שבו האב־טיפוס פועל לבין הדרישה בטכנולוגיית היעד:

| שדה | משמעות |
|---|---|
| id | מזהה קבוע, למשל profile.save |
| kind | button / data / action / permission / connection |
| prototypeBehavior | mock — דמה, local — התנהגות מקומית, unconnected — טרם חובר |
| targetBehavior | real — דרוש חיבור אמיתי, local — התנהגות מקומית מקבילה, omit — לא עובר לייצור |
| description, trigger, expected | פירוט, תנאי הפעלה ותוצאה |
| states, errors | מצבים נדרשים ושגיאות רלוונטיות (errors ריק אם אין) |
| codeRefs | קבצי קוד קיימים תחת src, mock או simulation |
| realTarget | תיאור החיבור האמיתי אם targetBehavior=real; אחרת null |
| omitReason | הסבר כאשר targetBehavior=omit |
| invokes | לכפתור: מזהי הפעולות שהוא מפעיל; המצב והחיבור של הכפתור תואמים לפעולות |
| bindingId | לכל נתון/פעולה/הרשאה/חיבור מדומים (לא כפתור): מזהה ב-simulation/bindings.json |

לדוגמה בלבד (לא תיעוד של רכיב שכבר קיים):

```json
{
  "id": "file.delete",
  "kind": "action",
  "prototypeBehavior": "mock",
  "targetBehavior": "real",
  "description": "מחיקת קובץ",
  "trigger": "אישור מחיקה לאחר בקשה",
  "expected": "הקובץ נעלם והרשימה מתעדכנת",
  "states": ["confirmation", "loading", "success"],
  "errors": ["permission-denied", "not-found", "network-failure"],
  "codeRefs": ["prototype/mock/files.js"],
  "realTarget": "שירות מחיקת קבצים עם אימות ובדיקת הרשאות",
  "bindingId": "delete-file"
}
```

בכל קובץ שמוזכר מוסיפים סמן קוד, לדוגמה `// @dc-binding file.delete`, סמוך למימוש/לשימוש בפועל. כפתור שמפעיל פעולה זו מקבל id נפרד, kind=button, invokes=["file.delete"] וסמן משלו. כפתור סגירת תצוגה מקומית, לדוגמה, מקבל local בשתי התחולות ומצביע לפעולה מקומית נפרדת. כלי הסימולציה ותוכן ייחודי לדמה מסומנים omit עם הצדקה. אין להסתיר חיבורים שדורשים מימוש אמיתי תחת local.

הקובץ simulation/bindings.json הוא מקור ההצהרות שמועבר ל-createSimulation: id, kind, description, realTarget, cleanBehavior. כל binding חייב להופיע במפרט החיבורים, וכל פריט דמה שאינו כפתור חייב להצביע ל-binding עם kind מתאים ויעד אמיתי זהה. כאשר רכיב דמה אינו מועבר לייצור, realTarget בהצהרת הסימולציה מתאר במפורש שאין יעד, אך במפרט החיבורים realTarget הוא null ו-omitReason מסביר מדוע. נתוני הדמה עצמם ותרחישים נשארים בקוד/fixtures של הפרויקט. אין להשתמש בהם בחיבור אמיתי.

הכלי בודק הפניות, סמני קוד והתאמה מבנית, אך לא יכול לגלות כפתור שלא תועד ואף לא סומן. הסקיל נדרש לסקור את כל הממשק, כולל שדות מקוננים, כפתורים, הרשאות, חיבורים, מצבים ופעולות, ולעדכן את המפרט יחד עם השינוי. לממשק סטטי באמת אפשר להשאיר entries ריק בצירוף noConnectionsReason מפורש.

## 3. בדיקות ואישור

כל השינויים עד אישור נשארים באותה גרסת draft, כולל כל השיפורים במהלך הסשן. אין להעלות מספר על כל שינוי.

```bash
python3 tools/prototype.py --project /path/to/project status
python3 tools/prototype.py --project /path/to/project checklist
```

checklist דורש מסכים אמיתיים, React, נקודת הרצה, lockfile וקוד בדיקה. הוא מפרט בדיקות לכל מסך ומצב, תהליך, חיבור ומצב/שגיאה, לצד בדיקה נקייה, סימולציה, RTL/נגישות/רספונסיביות, סקירת החיבורים והתלויות. לכל מזהה בדיקה מספקים בקובץ כיסוי זמני:

```json
{
  "review/clean-mode": {
    "result": "passed",
    "evidence": ["prototype/evidence/clean-mode.png"]
  }
}
```

זו דוגמה חלקית בלבד; יש למלא את כל המפתחות בפלט checklist בראיות אמיתיות (תוצאות בדיקה, צילומים, דו"ח סקירה). לא להעתיק דוגמה או לסמן passed ללא בדיקה. הכלי דורש התאמת כיסוי מלאה ומוודא קיום וטביעת הראיות; הוא אינו מוכיח סמנטית תוכן ראיה.

```bash
python3 tools/prototype.py --project /path/to/project verify --coverage /path/to/coverage.json --test-command npm test
python3 tools/prototype.py --project /path/to/project check
```

verify מריץ פקודה מפורשת מתוך prototype, ללא shell, שומר לוג וקבלת אימות לאחר הצלחה בלבד ושינוי בקלטים מבטל את הקבלה. יש לשמור את הקוד, ה-lockfile, קובצי הדמה, המפרט, הבדיקות והראיות ב-Git. אין לשמור סודות. קבצים שנדרשים לשחזור לא יכולים להיות מוחרגים מ-Git; node_modules, dist וכיסוי מחולל אינם חלק מהגרסה. כל שינוי לאחר verification דורש אימות מחדש.

**רק לאחר אישור מפורש מהמשתמש** ושמירת כל השינויים ב-commit (checkout נקי), הסקיל מפעיל:

```bash
python3 tools/prototype.py --project /path/to/project approve --confirmation "תוכן האישור האמיתי"
```

הכלי מקבע manifest במצב approved ב-commit ומוודא שה-snapshot מתוך Git תואם לראיות. הוא יוצר annotated tag מקומי prototype/v1.0.0 (או הגרסה הרלוונטית), ללא force או מחיקת תג. גם אם הסקיל יכול להריץ את הפקודה, אסור לו להמציא אישור. יש לדחוף לענף הפרויקט ול-GitHub את התג המדויק לאחר האישור, בהתאם להרשאת המשתמש; הכלי עצמו אינו דוחף לרשת. אם יצירת התג נכשלה אחרי יצירת הקומיט, ניתן לחזור על approve עם אותו אישור לאחר פתרון התקלה. רשומות שאינן tagged snapshots תקפים אינן גרסאות מאושרות למימוש.

## 4. שינויים לאחר אישור וחלופות

```bash
python3 tools/prototype.py --project /path/to/project next minor
python3 tools/prototype.py --project /path/to/project next patch
python3 tools/prototype.py --project /path/to/project next major
```

אלה חלופות לפקודה אחת, לא רצף פקודות. next פותח ענף עבודה חדש רק מגרסה מאושרת ונקייה. לדוגמה 1.0.0 → 1.1.0 לשיפור, 1.1.0 → 1.1.1 לתיקון קטן, 1.1.1 → 2.0.0 לשינוי רחב. במצב draft לא פותחים גרסה חדשה; ממשיכים לתקן אותה. התג והקומיט שאושרו נשמרים. קבלת האימות הקודמת אינה תקפה לגרסה החדשה.

אם רוצים חלופה מהותית מקודמת שלא תשנה את מקום העבודה הנוכחי:
```bash
python3 tools/prototype.py --project /path/to/project next major --from-version 1.0.0 --worktree /path/to/new-alternative
```

הכלי בוחר מספר חדש לפי הגרסה הגבוהה ביותר שהוקצתה בתגים ובענפי prototype/work, ומקבע base מדויק. גרסה מאושרת קודמת ניתנת לפתיחה ובדיקה בלי לשנות את הגרסה הפעילה. נתיב ה-worktree חייב להיות חדש ומחוץ לעותק הפעיל.

## 5. בחירה ושחזור

```bash
python3 tools/prototype.py --project /path/to/project list
python3 tools/prototype.py --project /path/to/project inspect 1.0.0
python3 tools/prototype.py --project /path/to/project restore 1.0.0 --worktree /path/to/restored
```

list/inspect מאמתים את הקומיט המתויג עצמו ואת הקבלה, לא את הענף הפעיל. restore יוצר checkout נפרד של הקומיט המאושר, ללא reset או דריסה. המימוש האמיתי (שלב נפרד) יתבסס על תוצר inspect של גרסה שהמשתמש בחר במפורש, ויעביר את העיצוב והחיבורים ליעד בלי סימולציה. אישור אב־טיפוס בלבד לא מתחיל את המימוש.

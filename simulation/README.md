# Design Core Simulation

מסגרת סימולציה עצמאית ל-React, גרסת עבודה **1.0.0**. אינה תלויה באפליקציה, בספריית רכיבי המקור או בנתוני דמה קבועים. היא מיועדת **לאב־טיפוס בלבד**; לא מתקינים ולא מייבאים אותה במוצר הסופי.

## מה כלול

- אייקון צף קטן (36×36 פיקסלים), ניתן לגרירה עם עכבר ומגע ומעבר באמצעות מקשי חיצים. נשאר גלוי גם כשהסימולציה כבויה.
- לחיצה פותחת/סוגרת סרגל צד, ללא לשוניות קשיחות. הסרגל בצד הנגדי לאייקון, ניתן לסגירה במקש Escape, לא חוסם את האפליקציה.
- מתג הפעלה/כיבוי: ברירת המחדל כבויה והאפליקציה מקבלת ערכי בסיס נקיים. כיבוי מסתיר את **כל** מצב הדמה של המסגרת, ללא מחיקה; אפשר להדליק מחדש.
- ניקוי כל הדמה (מצב ריק) ואיפוס לברירות המחדל של הפרויקט. אין שינוי לנתונים אמיתיים.
- תרחישים ופקדים מותאמים לפרויקט: תוכן, תמונות וקבצים מדומים, מילוי טפסים, סוגי משתמשים, הרשאות מדומות, זמן, טעינה, הצלחה ושגיאה. שום תפקיד, תרחיש או שדה אינו מובנה מראש.
- פעולות מדומות אסינכרוניות מקבלות AbortSignal; כיבוי, ניקוי, איפוס והחלפת תרחיש מבטלים תוצאות עתידיות של פעולות ישנות, גם לאחר הדלקה מחדש. אם תרחיש הותיר מצב ביניים, מנקים או מאפסים אותו מפורשות.

## שילוב בפרויקט React

יש לקבע גרסת מסגרת וקומיט Design Core מדויק בפרויקט. ניתן להתקין את התיקייה כ-dependency מקומית מעותק נעוץ של המאגר או להעתיק את קבצי המסגרת בלבד. לא להשתמש במקור משתנה ללא pin. React ו-React DOM הם peer dependencies; אין צורך בעוד תלות בזמן הריצה.

דוגמה להמחשה בלבד — ההגדרות, התרחישים והנתונים נמצאים בפרויקט, **לא בספרייה הכללית**:

```jsx
import {
  createSimulation, SimulationProvider, SimulationToolbar,
  useSimulation, useMockValue
} from "@design-core/simulation";
import "@design-core/simulation/styles.css";

const simulation = createSimulation({
  bindings: [
    {
      id: "profile",
      kind: "data",
      description: "פרופיל מדומה לבדיקת הטופס",
      realTarget: "טעינת פרופיל מחשבון המשתמש המאומת",
      cleanBehavior: "טופס ריק ללא פרופיל דמה"
    },
    {
      id: "save-profile",
      kind: "action",
      description: "שמירה מדומה של פרופיל",
      realTarget: "שירות שמירת פרופיל עם בדיקת הרשאות",
      cleanBehavior: "אין שמירה חיצונית; הטופס נשאר מקומי"
    }
  ],
  initialData: {},
  scenarios: [
    {
      id: "fill",
      label: "מלא את טופס הדוגמה",
      apply: data => ({ ...data, profile: { name: "משתמש דוגמה" } })
    }
  ]
});

function PrototypeApp() {
  const { store, enabled } = useSimulation();
  const profile = useMockValue("profile", { name: "" });

  async function save() {
    if (enabled) {
      await store.runMock("save-profile", async ({ update }) => {
        update(data => ({ ...data, profile: { ...profile, saved: true } }));
      });
    }
    // במצב נקי מטפלים רק בהתנהגות המקומית המותרת.
    // אין חיבור אמיתי באב־טיפוס.
  }

  return <>
    <main>
      <p>{profile.name || "אין פרופיל"}</p>
      <button onClick={save}>שמור</button>
      {/* בפרויקט, העבר ערכים לרכיבי UI דרך חוזה/מתאם. */}
    </main>
    <SimulationToolbar>
      <button onClick={() => store.update(({profile, ...rest}) => rest)}>
        מחק נתון דמה יחיד
      </button>
    </SimulationToolbar>
  </>;
}

export default function App() {
  return <SimulationProvider store={simulation}>
    <PrototypeApp />
  </SimulationProvider>;
}
```

בארכיטקטורה בפועל רכיבי UI טהורים מקבלים props ופעולות מהמתאם; ה-hooks מופעלים בשכבת המתאם של האב־טיפוס, לא בתוך רכיבים משותפים לייצור. מתאם נקי מבצע התנהגות מקומית בלבד או מציג מצב ריק. המוצר האמיתי מחליף אותו במתאם אמיתי ללא imports של simulation.

## תיעוד וחוזה

- `bindings`: לכל נתון/פעולה/הרשאה/חיבור מדומים מזהה מפורש, kind (data, action, permission, connection), description, realTarget ו-cleanBehavior. ה-store דוחה מפתחות לא מוצהרים ופעולות מדומות לא מוצהרות. כל הרשאה כאן **מדומה בלבד**, אינה מעניקה גישה אמיתית.
- `initialData`: אובייקט JSON עם מפתחות שהוגדרו ב-bindings (למעט action); אפשר להשאיר ריק. יש לפרט במפרט החיבורים של הפרויקט גם שדות מקוננים והתנהגות נדרשת.
- `scenarios`: מערך אופציונלי של id, label ופונקציית apply טהורה המחזירה את מצב הדמה הבא. אין מגבלה על סוגי התרחישים. אין לקרוא לשירותים אמיתיים ב-apply או בפעולות mock.
- `SimulationToolbar` מקבל children חופשיים (כל רכיב React הדרוש לפרויקט, כולל בקר העלאת תמונת דמה, קלט זמן וכו'), labels חלופיים, dir ו-portalTarget אופציונלי. ברירת המחדל בעברית ו-RTL. הסרגל אינו מספק תפריט הרשאות קבוע. כפתורים ותרחישים מותאמים לצרכים בלבד.
- `useSimulation()` מחזיר store, enabled ו-mockData. כאשר כבוי mockData הוא null; `useMockValue(id, cleanValue)` מחזיר את ערך הבסיס ללא דמה כאשר כבוי או כשהמפתח נמחק.
- `store.update/replace`: עדכון מצב מדומה בלבד בזמן מופעל. הנתונים מוקפאים ומנותקים מהקלט.
- `store.clear/reset`: ניקוי/איפוס דמה גם כשהכלי כבוי; אינם משנים מצב הפעלה.
- `store.runMock(id, handler)`: נועד לפעולה מדומה מוצהרת בלבד, ומספק read, update, replace, signal מוגבלים לפעולה הנוכחית. כשהכלי כבוי handler אינו רץ. פעולות מתמשכות צריכות לכבד signal. כל שינוי מצב מדומה אסינכרוני חייב לעבור דרך context של הפעולה; אסור להפעיל פעולות של שרת אמיתי.
- `store.dispose()`: משחרר מאזינים ומבטל פעולות במקרה שהאב־טיפוס נפרק לצמיתות. Store נוצר פעם אחת לכל instance של האב־טיפוס, לא בכל render.

אין localStorage, סודות, הרשאות אמיתיות, רשת או backend בספרייה. המנגנון אינו שכבת אבטחה: קוד פרויקט חיצוני עלול לבצע פעולות בעצמו; אין לחבר שירות אמיתי לקוד סימולציה.

## גרסאות ושחזור

`package.json` ו-SIMULATION_VERSION מזהים את גרסת העבודה העצמאית. תג השחרור המתוכנן הוא `simulation/v1.0.0` רק לאחר אישור ובדיקות; מהדורת Design Core והסקיל מנוהלות בנפרד. כל אב־טיפוס מקבע את מספר הגרסה ואת קומיט המקור של המסגרת, נוסף על תרחישים והגדרות מקומיים. לא משדרגים גרסה מאושרת בדיעבד.

## בדיקות

```bash
cd simulation
npm ci
npm test
npx playwright install chromium
npm run test:browser
```

אפשר להגדיר CHROMIUM_PATH לנתיב של דפדפן Chromium תקין שכבר מותקן. בדיקות הדפדפן בונות fixture זמני עם React ומריצות אותו בדפדפן headless; נתוני ה-fixture אינם חלק מהמסגרת או אינדקס הרכיבים. פקודות אלה אינן מפרסמות גרסה. 

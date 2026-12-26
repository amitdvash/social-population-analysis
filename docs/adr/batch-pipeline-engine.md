# 0002: מנוע עיבוד בקבוצות משותף (Batch Pipeline Engine)

תאריך: 08/11/2026 · לבחינה מחדש: ספרינט 2, כשנכנסות משימות רקע ושמירת תוצאות קבועה.

דרישות: `docs/requirements/batch-pipeline-engine.md`.
תרשים מחלקות: `docs/diagrams/batch-pipeline-engine.md`.

## הקשר

מודולי הניתוח (שאלונים, רגשות, נושאים) צריכים לרוץ על מיליוני פוסטים בלי לטעון את הדאטהסט
לזיכרון, לשרוד נפילה ולא לשכפל תוצאות (`docs/team-guide.md`, "Saving results and recovery").
ADR 0001 נותן `ParquetDAO` שמזרים פוסטים כ-`pyarrow.Table` בקבוצות. חסרה שכבה משותפת בין
ה-DAO לבין כל מודול: מי עוטף את הקבוצות, מי מריץ את העיבוד, מי שומר, ואיך מדלגים על מה
שכבר הושלם.

## החלטה

1. **תפקידים נפרדים.** `ParquetDAO` קורא Parquet ומזרים `(batch_index, pa.Table)`, ורק הוא מכיר
   DuckDB. המקורות ב-`shared/batch_source.py` הופכים את הזרם ל-`Batch`: `PostBatchSource` עוטף כל
   chunk של ה-DAO (חלוקת POST), ו-`AuthorBatchSource` מקבץ מחדש לקבוצות של כותבים שלמים (חלוקת
   AUTHOR). `run_pipeline` (`shared/pipeline.py`) מעבד ושומר. `Processor` הוא type alias, ו-`ResultStore`
   הוא Protocol.

2. **`Batch(index, table)` עם טבלת Arrow.** `index` הוא `int` קפדני ואי-שלילי, והמודל קפוא. אין
   אובייקט Pydantic לכל שורה (`backend/AGENTS.md`).

3. **מקורות קונקרטיים, בלי `BatchSource` Protocol.** `run_pipeline` מקבל `Iterable[Batch]` ולא מכיר
   אף מקור. שני המקורות הם generators שלא נוגעים ב-DAO עד ה-`next()` הראשון.

4. **עיבוד סדרתי ועצל.** קבוצה אחת נמשכת, מעובדת ונשמרת לפני הבאה. אין `list()` ואין מקביליות.
   זיכרון של קבוצה אחת בערך הוא מטרת תכן, והוא תלוי בכך שגם המקור, ה-Processor וה-Store לא צוברים.

5. **חוזה ה-Processor.** `Processor = Callable[[Batch], BatchResult]`. אם `result.index != batch.index`
   נזרקת `ValueError` לפני השמירה.

6. **ה-Store הוא נקודת השמירה.** `is_complete(index)` נבדק לפני העיבוד, כך שקבוצה שהושלמה לא עולה
   שוב (למשל בקריאות LLM). אין רכיב checkpoint נפרד ("הקבצים הם מקור האמת").

7. **שגיאות עוברות הלאה.** אין try/except ואין ניסיונות חוזרים. מה שנשמר לפני השגיאה נשאר, והרצה
   חוזרת מדלגת עליו.

8. **`RunSummary(processed, skipped)`** סופר קבוצות.

9. **`AuthorBatchSource`: סריקה זורמת אחת.** השורות מקובצות לפי `author_seq // authors_per_batch`,
   שהוא גם האינדקס. זה עובד כי האינג'סטיה גוזרת את `post_seq` מ-`author_seq`, וה-DAO קורא לפי
   `post_seq`, ולכן הפוסטים של כל כותב רציפים בזרם (גם כשהם מתפרסים על כמה chunks). האינדקס תלוי
   רק בדאטהסט וב-`authors_per_batch`. קבוצה בלי פוסטים לא מופיעה, כך שיכולים להיות חורים באינדקסים.
   זרם שלא ממוין לפי `author_seq` זורק `ValueError`. קבוצה מכילה את כל הפוסטים של הכותבים שלה, ולכן
   כותב פורה מאוד יוצר קבוצה גדולה.

10. **פשרת טיפוסים ב-Arrow.** ל-pyarrow אין stubs, ולכן mypy רואה את `pa.Table` כ-`Any`, ורק
    הבדיקה של Pydantic בזמן ריצה תופסת טבלה מסוג שגוי.

## חלופות שנדחו

- **ה-DAO מחזיר `Batch`:** כך `datasets` היה תלוי ב-`shared.types`.
- **עטיפה בתוך `run_pipeline`:** מערבבת קריאה עם תזמור ומחייבת את ה-pipeline להכיר את ה-DAO.
- **`BatchSource` Protocol כבר עכשיו:** אין מי שמקבל מקור באופן פולימורפי.
- **`get_author_posts()` לכל כותב:** שאילתת DuckDB נפרדת לכל כותב.
- **`process_batch -> list[Result]`:** אין אינדקס לאמת ואין טבלת Arrow שנכתבת ישר ל-Parquet.
- **Processor שמחזיר `pa.Table` בלבד:** לא נשאר מה לאמת.
- **רכיב checkpoint נפרד מה-Store:** שני מקורות אמת שיכולים לסתור זה את זה.
- **תפיסת שגיאות בתוך ה-pipeline:** מסתירה כישלונות לפני שיש מדיניות מוגדרת.
- **עיבוד מקבילי:** לא נדרש, ומסבך סדר, זיכרון והמשכה.

## השלכה

- החלטה 5 ב-ADR 0001 ("`shared/pipeline.py` עוטף את הטבלה ל-`Batch` בעצמו") מוחלפת: המקורות עושים זאת.
- גבולות קבוצה יציבים ב-POST, שנדרשים להמשכה לפי אינדקס, מגיעים מ-`ParquetDAO` מאז התיקון של #22 (PR #25).

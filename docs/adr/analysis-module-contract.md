# 0005: חוזה מודול ניתוח: פרמטרים, חלוקה, תוצאה, תור ורישום (Issue #77)

תאריך: 06/12/2026 · לבחינה מחדש: כשמגיע מודול שלא נכנס לשלב batched אחד (מידול נושאים), או כשהממשק
צריך רשימה דינמית של מודולים.

מסמכים קודמים: `docs/adr/batch-pipeline-engine.md` (ADR 0002), `docs/adr/result-store-resume.md` (ADR 0003),
`docs/requirements/jobs.md`. זהות הדאטהסט נשענת על `docs/adr/dataset-upload.md` (ADR 0004, PR #81).

## הקשר

הפלטפורמה משווה אוכלוסיות של כותבים, והרחבה היא דרישה: ניתוח חדש או מודל חלופי נוספים כשמממשים
ממשק ונרשמים, בלי לגעת במודולים אחרים. המנוע, השמירה וריצות הרקע כבר קיימים, ו-`JOB_TYPES` עדיין ריק.
חסרה הגדרה של מודול ניתוח: מה הוא מספק, איך נראית התוצאה שלו ואיך הוא מתחבר. בלי הגדרה כזו, השאלון
(#16) והרגשות יחוברו כל אחד בדרך אחרת, ול-#73 לא תהיה דרך אחת לתעד.

## החוזה בקצרה

מודול ניתוח מספק ארבעה דברים:

1. **הצהרה** `MODULE: AnalysisModule`: שם, גרסה, מודל פרמטרים, חלוקה לקבוצות וסכמת תוצאה.
2. **`build_processor(params) -> Processor`**: מעבד קבוצה אחת לטבלת תוצאה.
3. **handler** `tasks.run(context)`: מאמת פרמטרים, מאתר את הדאטהסט וקורא ל-`run_analysis`.
4. **שורה ב-`JOB_TYPES`**: ה-handler, התור וה-timeout.

כל השאר משותף: `run_analysis` בונה את ה-DAO, את המקור ואת ה-Store, בודק את התוצאה ומריץ את
`run_pipeline`. `run_job` מנהל סטטוס, heartbeat, fencing ו-resume. מודול חדש לא משנה קוד משותף ולא
מודולים אחרים. הוא רק מוסיף את השורה שלו ב-`JOB_TYPES`.

**מוסכמה במסמך:** "חייב" ו"אסור" הם חלק מהחוזה. "מומלץ" הוא המלצה. קטעי "דוגמאות" ממחישים, ולא
מוסיפים דרישות.

### מה קיים ומה ייבנה

| קיים ב-main | ייבנה ב-#13 | ייבנה בכל מודול (#16, רגשות) |
|---|---|---|
| `run_pipeline(..., on_batch_done)`, `Processor`, `ResultStore` | `shared/analysis.py`: `AnalysisModule`, `AnalysisParams`, `run_analysis` | `constants.py`, `schemas.py`, `processor.py`, `tasks.py` |
| `PostBatchSource`, `AuthorBatchSource`, `ParquetDAO` | השדה `RunMetadata.config` | `router.py` ו-`service.py`, ה-endpoint |
| `ParquetResultStore`, `RunMetadata` (חמישה שדות) | `resolve_dataset`, איתור דאטהסט (תלוי ב-#81) | שורה ב-`JOB_TYPES` |
| `JOB_TYPES` (ריק), `runner.enqueue`, `run_job`, `JobContext` | `RunMetadataMismatchError` ב-Store, ו-`AppError` לדחיית resume | בדיקות המודול |

### מי אחראי על מה

| נושא | המודול | משותף |
|---|---|---|
| פרמטרים | מגדיר את `<X>RunParams` ומאמת ב-endpoint | `AnalysisParams` (#13), `runner.enqueue` (קיים) |
| דאטהסט | ה-handler קורא ל-`resolve_dataset` | `resolve_dataset` (#13) |
| חלוקה לקבוצות | מצהיר על `batch_unit` ועל הגדלים | DAO ומקור (קיימים), בחירה ביניהם ב-`run_analysis` (#13) |
| עיבוד | `build_processor` | `run_pipeline` (קיים) |
| תוצאה | מצהיר על `result_schema` ובונה טבלאות לפיו | בדיקת סכמה (#13), שמירה (קיים) |
| שחזוריות | `version` ו-`provenance` | `RunMetadata.config` (#13), השוואה ב-resume (קיים) |
| תור ו-timeout | שורה ב-`JOB_TYPES` | ניתוב ו-`run_job` (קיימים) |
| התקדמות ו-fencing | אסור לתפוס `JobSupersededError` | `report_progress` (קיים), העברה ל-`on_batch_done` (#13) |

## החלטה

1. **`AnalysisModule` הוא אובייקט הצהרה, לא מחלקת אב.** frozen dataclass ב-`shared/analysis.py`. כל
   מודול חייב להגדיר מופע אחד, `MODULE`, ב-`<module>/constants.py`:

   ```python
   class AnalysisParams(BaseModel):
       model_config = ConfigDict(frozen=True, extra="forbid")
       dataset_id: int

   @dataclass(frozen=True)
   class AnalysisModule:
       name: str                           # its key in JOB_TYPES
       version: str                        # bump when the same input may give different output
       params_model: type[AnalysisParams]
       batch_unit: Literal["POST", "AUTHOR"]
       batch_size: int
       result_schema: pa.Schema
       authors_per_batch: int | None = None

       @property
       def processor_id(self) -> str:
           return f"{self.name}@{self.version}"
   ```

   אסור שההצהרה תייבא ספריות ML, כי ה-API וה-light workers טוענים אותה.

2. **פרמטרים.** `params_model` חייב לרשת מ-`AnalysisParams`, ולכן תמיד כולל `dataset_id` (ה-id במסד) ודוחה
   שדות לא מוכרים. ה-endpoint חייב לאמת את הפרמטרים ולבדוק שהדאטהסט שייך לפרויקט **לפני**
   `runner.enqueue`, כך שריצה שגויה לא נכנסת לתור. ה-handler מאמת שוב מ-`context.params`, כי ב-worker
   הפרמטרים מגיעים כ-JSON משורת ה-job.

3. **החלוקה לקבוצות היא תצורה תפעולית של המודול, לא פרמטר של החוקר.** את `batch_unit` (`POST` או
   `AUTHOR`) ואת `batch_size` (ו-`authors_per_batch`, חובה ב-AUTHOR ו-null ב-POST, כמו ב-`RunMetadata`)
   קובע המודול.
   - **אותה משמעות לכל גודל:** הגדלים קובעים זיכרון, מספר קבצים (`docs/adr/result-store-resume.md`) ומשך
     batch. המודול חייב לעבד כל יחידה (פוסט או כותב) כך שהתוצאה שלה לא תלויה בגבולות הקבוצה.
   - **חריג:** הבדל מספרי קטן שנובע מהחלוקה, למשל דרך padding במודל, מותר רק אם המודול מתעד אותו
     ובודק אותו. הגדלים נשמרים ב-`RunMetadata`, ולכן resume דוחה גודל אחר.
   - **משך:** כל batch חייב להסתיים בפחות מ-10 דקות, אחרת ה-fencing לא מבטיח כותב אחד לתיקייה
     (`jobs.md`). מומלץ לבחור את הגדלים לפי מדידה, ובספק LLM לפי מגבלת הקצב שלו.

4. **סכמת התוצאה מפורשת וקבועה למודול**, לכל הריצות שלו.

   | עמודה | חובה | טיפוס | nullable |
   |---|---|---|---|
   | `author_id` | תמיד | `pa.string()` | `False` |
   | `post_id` | ב-`POST`. ב-`AUTHOR` מותרת | `pa.string()` | `False` |
   | כל עמודה אחרת | לפי המודול | כל טיפוס | מותר |

   - **אין דרישה לשורה אחת לכל כותב או פוסט.** מודול יכול להוציא כמה שורות לכל יחידה.
   - **בדיקה בהצהרה** (`__post_init__`), כדי שהצהרה שגויה תיכשל ב-import:
     - עמודות הזהות בטיפוס ובדגל הנכונים, ובלי שמות כפולים.
     - `batch_size > 0`.
     - ב-`AUTHOR`, `authors_per_batch > 0`. ב-`POST`, `authors_per_batch` הוא `None`.
   - **בדיקה בכל batch**, לפני השמירה: `table.schema.equals(module.result_schema, check_metadata=False)`
     (שמות, סדר, טיפוסים ו-nullable, בלי עמודות חסרות או נוספות), ו-`null_count == 0` בעמודות הזהות. הבדיקה
     השנייה נחוצה כי pyarrow לא אוכף `nullable=False`. כשל זורק
     `ValueError`, כמו אינדקס שגוי ב-`run_pipeline`, כי זה באג במודול.
   - **טבלה ריקה תקינה רק אם היא בסכמה המוצהרת,** למשל `result_schema.empty_table()`
     (`docs/adr/result-store-resume.md`, החלטה 8).
   - **ה-metadata של סכמת Arrow לא נבדק ולא נושא provenance.** המקור היחיד הוא `metadata.json` (החלטה 5).
   - **פלט לפרשנות ולשחזור:** המודול חייב לשמור את הפלט שנדרש כדי לפרש ולשחזר את התוצאה, למשל
     הסתברות לכל תווית ולא רק התווית שנבחרה. אין חובה לשמור את התשובה הגולמית המלאה של ספק. ערך נגזר
     הוא עמודה נוספת, ולא מחליף את הפלט שממנו חושב.
   - **ציונים הם הערכות מחקריות** של תכונות בטקסט, ולעולם לא אבחנה (`AGENTS.md`). מסמכי המודול והממשק
     חייבים לומר זאת.
   - **מה המודול בודק בעצמו:** ייחודיות שורות, טווחי ערכים וקשרים בין עמודות.
   - **שינוי בסכמה חייב להעלות `version`.**

5. **שחזוריות.** `processor_id` נגזר מ-`name@version`, ואף אחד לא כותב אותו ביד. ל-`RunMetadata` נוסף
   `config: dict[str, JsonValue]` (ברירת מחדל `{}`), ו-`run_analysis` ממלא אותו:
   `{"params": params.model_dump(mode="json"), "provenance": <מה שהמודול מעביר>}`.
   - **כלל:** כל מה שמשפיע על הפלט חייב להופיע ב-`version`, ב-`params` או ב-`provenance`. resume לא מזהה
     שינוי במשהו אחר.
   - **מזהים בלתי משתנים:** מודל מזוהה ב-revision מדויק (commit hash), לא בשם ענף או תג. פרומפט והגדרת
     שאלון מזוהים בגרסה שהתוכן שלה לא משתנה אחרי שפורסם: שינוי בתוכן הוא גרסה חדשה.
   - **`params`** נשמרים אוטומטית, ולכן אף מודול לא יכול לשכוח אותם.
   - **השוואה ב-resume:** `ParquetResultStore` כבר משווה את כל השדות של `RunMetadata`, ולכן גם את `config`.
     אלגוריתם ההשוואה וההמשכה לא משתנה.
   - **זהות הדאטהסט:** `RunMetadata.dataset_id` הוא שם תיקיית הדאטהסט, ה-UUID של `storage_dir`
     (`docs/adr/dataset-upload.md`, החלטה 3). התיקייה נכתבת פעם אחת ולא משתנה, ולכן היא מזהה בדיוק את
     הקבצים שנקראו (`docs/adr/result-store-resume.md`, החלטה 7). תלוי ב-PR #81.

6. **איתור דאטהסט: `resolve_dataset` משותף.** #13 מספק `resolve_dataset(project_id, dataset_id) -> Path`.
   - **מה היא עושה:** ניגשת למסד בעצמה, מוודאת שהדאטהסט קיים ושייך לפרויקט, ומחזירה את התיקייה.
   - **כשל:** זורקת `AppError` עם קוד קבוע, כך שמשתמש רואה למה הריצה נכשלה.
   - ה-handler חייב לקרוא לה עם `context.project_id`. אסור למודול לאתר דאטהסט בעצמו.
   - `run_analysis` מקבל את התיקייה ולא תלוי במסד.

7. **`run_analysis` מריץ שלב batched, אחד לכל המודולים** (#13):

   ```python
   def run_analysis(
       module: AnalysisModule,
       params: AnalysisParams,
       dataset_dir: Path,
       provenance: dict[str, JsonValue],
       process: Processor,
       run_dir: Path,
       report_progress: Callable[[int, int | None], None],
   ) -> RunSummary: ...
   ```

   1. בונה `RunMetadata` מההצהרה, משם התיקייה ומה-config.
   2. פותח `ParquetResultStore(run_dir, metadata)`, כך ש-metadata שונה נדחה לפני ה-batch הראשון. ה-handler
      כבר קרא ל-`build_processor` לפני כן, ולכן ייתכן שמודלים או ספק כבר נטענו.
   3. בונה `ParquetDAO(dataset_dir, module.batch_size)` ואת המקור לפי `batch_unit`.
   4. עוטף את `process` בבדיקת הסכמה (החלטה 4).
   5. קורא ל-`run_pipeline` עם `on_batch_done=lambda done: report_progress(done, total)`. `total` הוא
      `dao.num_batches()` ב-POST ו-`None` ב-AUTHOR (`jobs.md`).

   - **אין בה התניה לפי מודול.** `run_pipeline` לא משתנה. ב-`ParquetResultStore` משתנה רק סוג החריגה
     (בהמשך).
   - **התקדמות ו-fencing:** `report_progress` נקרא אחרי כל batch שנשמר או דולג, והוא זורק
     `JobSupersededError` כש-worker כבר לא רשאי לכתוב. אסור לתפוס את השגיאה.
   - **resume:** אותו job id, אותם `params` שמורים ואותה תיקייה (`data/results/job_{id}`). לכן נוצר אותו
     `RunMetadata`, ו-`run_pipeline` מדלג על כל batch שיש לו part.
   - **metadata שלא מתאים ב-resume** (גרסה, provenance או גדלים שהשתנו):
     - **הבעיה היום:** ה-Store זורק אותו `ValueError` גם כש-`metadata.json` פגום, וגם כשיש בתיקייה קבצים בלי
       `metadata.json`.
     - **ב-Store:** #13 מוסיף חריגה צרה, `RunMetadataMismatchError(ValueError)`, שה-Store זורק **רק** כשה-metadata
       השמור תקין ושונה.
     - **ב-`run_analysis`:** הוא תופס רק אותה, וזורק `AppError` עם קוד קבוע (למשל `run_config_changed`) והודעה
       קריאה. כך הריצה נכשלת "with that reason", כמו ש-`jobs.md` דורש.
     - **שאר כשלי האחסון** עוברים הלאה כמו היום, ולא מוצגים כשינוי תצורה.

8. **`JOB_TYPES` הוא הרישום היחיד, והוא קובע את התור.** כל מודול מוסיף ב-`jobs/constants.py` שורה
   `"<name>": JobTypeConfig(handler="src.<module>.tasks.run", queue=..., timeout_seconds=...)`.
   - המפתח חייב להיות `MODULE.name`.
   - **התור:** `light` לעבודה שמחכה לשירות חיצוני, `heavy` למודל מקומי שמעסיק את המעבד.
   - **ה-handler כמחרוזת import:** `jobs` לא מייבא מודולי ניתוח, ו-light worker לא טוען ספריות ML.
   - כל מודול חייב לבדוק ש-`JOB_TYPES[MODULE.name].handler` מצביע על ה-`tasks.run` שלו.

9. **קבצי המודול** (לפי `backend/AGENTS.md`):

   | קובץ | תוכן | נטען ב- |
   |---|---|---|
   | `constants.py` | `MODULE`, `result_schema`, revisions וגרסאות | API ו-worker |
   | `schemas.py` | `<X>RunParams(AnalysisParams)` | API ו-worker |
   | `router.py`, `service.py` | endpoint ו-`start_run`, שקורא ל-`runner.enqueue(session, access, MODULE.name, params)` | API |
   | `tasks.py` | `run(context)` | worker בלבד |
   | `processor.py` | `build_processor(params)`. טוען מודלים או ספק פעם אחת לכל job | worker בלבד |

   - **ה-API לא טוען torch:** אסור ש-`router.py` ו-`service.py` ייבאו את `tasks.py` או את `processor.py`.
   - **`run_job` (קיים)** פותח session ומסמן סטטוסים.
   - **`tasks.run` דק:** פרמטרים, `resolve_dataset`, `build_processor` ו-`run_analysis`. הלוגיקה נמצאת ב-
     `processor.py`.

10. **ה-handler חופשי, ו-`run_analysis` הוא עזר.** ל-`AnalysisModule` אין מתודת `run`, ו-`run_analysis`
    מקבל `run_dir` ולא את `JobContext`. **החוזה מגדיר במלואו רק מודולים של שלב batched אחד, `POST` או
    `AUTHOR`.** לניתוח על כל הקורפוס או בכמה שלבים עוד אין תכנון ("מחוץ להיקף").

## איך מוסיפים מודול חדש

מודול לדוגמה, `example`, שנותן ציון לכל פוסט. **זה פסאודו-קוד:** `AnalysisParams`, `AnalysisModule`,
`run_analysis` ו-`resolve_dataset` ייכתבו ב-#13. השמות והחתימות מחייבים. מה שמסומן `...` הוא הקוד של
המודול עצמו.

```python
# src/example/schemas.py
class ExampleRunParams(AnalysisParams):
    threshold: float = 0.5

# src/example/constants.py: no ML imports
RESULT_SCHEMA = pa.schema([
    pa.field("post_id", pa.string(), nullable=False),
    pa.field("author_id", pa.string(), nullable=False),
    pa.field("score", pa.float32()),
])
MODELS = {"<org>/<model>": "<commit sha>"}
MODULE = AnalysisModule(
    name="example", version="1", params_model=ExampleRunParams,
    batch_unit="POST", batch_size=1000, result_schema=RESULT_SCHEMA,
)

# src/example/processor.py: worker only, heavy imports go here
def build_processor(params: ExampleRunParams) -> Processor:
    model = ...  # load once per job, at MODELS' revision

    def process(batch: Batch) -> BatchResult:
        scores = ...  # one score per row of batch.table
        table = pa.table(
            {"post_id": batch.table["post_id"], "author_id": batch.table["author_id"], "score": scores},
            schema=RESULT_SCHEMA,
        )
        return BatchResult(index=batch.index, table=table)

    return process

# src/example/tasks.py
def run(context: JobContext) -> None:
    params = ExampleRunParams.model_validate(context.params)
    run_analysis(
        MODULE,
        params,
        dataset_dir=resolve_dataset(context.project_id, params.dataset_id),
        provenance={"models": MODELS},
        process=build_processor(params),
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )

# src/jobs/constants.py: the only change outside the module is this one entry,
# added inside the existing JOB_TYPES dict next to the other modules' entries
    "example": JobTypeConfig(
        handler="src.example.tasks.run", queue=JobQueue.HEAVY, timeout_seconds=12 * 3600
    ),
```

- **מה עוד צריך:** endpoint ב-`router.py`, ו-`start_run` ב-`service.py` שמאמת את `ExampleRunParams` וקורא ל-
  `runner.enqueue(session, access, MODULE.name, params)`.
- **הבדיקות הנדרשות:** מפורטות ב"השלכה".

## דוגמאות

הדוגמאות מראות איך החוזה מכסה שני סוגי ריצה. הפרטים שייכים ל-Issues של המודולים.

**שאלון (#16): `AUTHOR`, תור `light`, כמה שורות לכל כותב.**

```python
class QuestionnaireRunParams(AnalysisParams):
    questionnaire_id: str
    provider: str
    model: str                                        # a pinned model version, never a floating alias

RESULT_SCHEMA = pa.schema([
    pa.field("author_id", pa.string(), nullable=False),
    pa.field("item_id", pa.string(), nullable=False),
    pa.field("score", pa.int8()),                     # null when the evidence is insufficient
])
MODULE = AnalysisModule("questionnaire", "1", QuestionnaireRunParams, batch_unit="AUTHOR",
                        batch_size=..., authors_per_batch=..., result_schema=RESULT_SCHEMA)
```

- **שורה לכל כותב ופריט:** כל השאלונים, בכל אורך, משתמשים באותה סכמה.
- **ציון לתכונה** נגזר בזמן קריאה.
- **`provenance`:** גרסת הפרומפט, גרסת הגדרת השאלון, וגרסת המודל המדויקת שהספק מדווח עליה. כך גם אם
  הספק מחליף מה שמאחורי שם המודל, הגרסה שרצה בפועל נשמרת.

**סנטימנט ורגשות, מודול אחד: `POST`, תור `heavy`, שני מודלים מקומיים באותו Processor.**

- **הסכמה:** `post_id`, `author_id`, שלוש הסתברויות סנטימנט, כל 28 ההסתברויות `emotion_<label>` כמו שהמודל
  מחזיר אותן, ושש עמודות נגזרות `ekman_<group>`.
- **דרישה של מודול הרגשות:** כל 28 ההסתברויות נשמרות, ו-Ekman לא מחליף אותן. כך חוקר יוכל לבחור בעתיד
  כל תת-קבוצה של התוויות, ואפשר לחשב מחדש מיפוי או ספים בלי להריץ שוב.
- **`provenance`:** ה-revision של כל מודל.

## חלופות שנדחו

- **מחלקת אב עם מתודות לכל ניתוח:** 4CAT מגדיר כל ניתוח כמחלקה אחת שמצהירה ומריצה. אצלנו הקוד שמריץ
  טוען ספריות ML, וה-API לא רשאי לטעון אותן.
- **רישום מודולים נוסף לצד `JOB_TYPES`:** שני מקורות לאותו שם ולאותו תור.
- **התור בתוך `AnalysisModule`:** `jobs` לא מייבא מודולים, ו-`enqueue` מנתב לפי `JOB_TYPES`.
- **`build_processor` כשדה של `AnalysisModule`:** ה-API טוען את ההצהרה, ולכן הוא היה מייבא את קוד ה-ML.
- **מודל Pydantic לתוצאה:** אסור ליצור אובייקט Pydantic לכל שורה (`backend/AGENTS.md`), והתוצאה היא טבלת
  Arrow. לכן הסכמה היא `pa.Schema`, ונבדקת פעם אחת לכל batch.
- **`batch_size` כפרמטר של החוקר:** אין לו משמעות מחקרית, והוא היה דורש גבולות ואימות לכל מודול.
- **hash של התצורה בתוך `processor_id`:** לא קריא, ואי אפשר לשחזר ממנו את התצורה.
- **provenance ב-metadata של סכמת Arrow:** מקור שני לצד `metadata.json`, שמועתק לכל part.
- **סכמה לכל ריצה** (עמודה לכל פריט שאלון): ה-parts של מודול אחד לא היו מתאחדים.
- **בדיקה של עמודות הזהות בלבד:** לא תופסת parts בצורות שונות באותה ריצה.
- **איתור הדאטהסט בתוך `run_analysis`:** היה מחייב אותה לפתוח session, וקושר את המנוע למסד.
- **`batch_unit="DATASET"` או כמה שלבים כבר עכשיו:** אין מודול שצריך את זה עד ההאקתון.

## השלכה

**#13 מוכן כש:**
- `AnalysisModule`, `AnalysisParams`, `run_analysis` ו-`resolve_dataset` קיימים כמתואר בהחלטות 1, 2, 6 ו-7.
- `RunMetadata.config` ו-`RunMetadataMismatchError` קיימים.
- יש בדיקות ל:
  - POST, AUTHOR, ו-resume שמדלג.
  - metadata שונה (`AppError`), ומנגד `metadata.json` פגום שלא מסווג כשינוי תצורה.
  - סכמה לא תואמת, null בעמודת זהות, והצהרה שגויה: סכמה, גדלים או `authors_per_batch`.
  - דאטהסט מפרויקט אחר.
- `run_analysis` משמש מודול אמיתי, כמו ש-AC של #13 דורש.

**מודול (#16, רגשות) מוכן כש:**
- הקבצים בהחלטה 9 והשורה ב-`JOB_TYPES` קיימים.
- כל מזהה בגרסה בלתי משתנה (החלטה 5).
- יש בדיקה שה-Processor מחזיר טבלאות לפי `result_schema`, עם ספק או מודל מדומה.
- יש בדיקה שהרישום ב-`JOB_TYPES` מצביע על ה-`tasks.run` שלו.
- נמדד שכל batch מסתיים בפחות מ-10 דקות.

**עוד:**
- **`docs/adr/result-store-resume.md`, החלטה 6:** `RunMetadata` מקבל את `config`, ו-`dataset_id` שלו הוא
  ה-UUID של תיקיית הדאטהסט. ה-Store זורק `RunMetadataMismatchError` כשה-metadata שונה.
- **PR #81:** `resolve_dataset` וזהות הדאטהסט תלויים בטבלת הדאטהסטים וב-`docs/adr/dataset-upload.md` שלו.
- **#73** מתעד את המסמך כמדריך למודול חדש, ומעדכן את `docs/team-guide.md` ("מודולריות דרך מחלקות אב"
  ועץ הקבצים) כך שיפנה אליו.
- **ריצה שלא הסתיימה לפני העלאת גרסה** לא ממשיכה. היא נכשלת עם סיבה ברורה, ומריצים אותה מחדש.
- **סיכון:** שינוי בקוד שמשפיע על הפלט בלי להעלות `version`. resume יערבב אז פלטים, ובדיקת הסכמה תתפוס
  את זה רק אם הסכמה השתנתה. ההגנה היא הכלל בהחלטה 5 וה-review.

## מחוץ להיקף

- **ניתוח על כל הקורפוס או בכמה שלבים** (מידול נושאים: האימון הוא צעד אחד על כל הקורפוס, ורק
  ה-embeddings מתחלקים לקבוצות, `docs/team-guide.md`). **המסמך הזה לא מגדיר אותו.**
  - שדות החלוקה ב-`AnalysisModule` מתארים שלב batched אחד.
  - `backend/AGENTS.md` קובע שתוצאות נכתבות רק דרך `run_pipeline`.
  - אין עדיין מקום לשמור מודל מאומן.
  - ה-handler החופשי וה-`run_dir` כארגומנט לא סוגרים את הדרך, אבל זה לא תכנון. מודול כזה כנראה יצטרך
    ADR נוסף.
- איסוף תוצאות לכל כותב, ייצוא וגרפים.
- רשימת מודולים דינמית בממשק.
- ניסיונות חוזרים ובידוד שורות בתוך batch.

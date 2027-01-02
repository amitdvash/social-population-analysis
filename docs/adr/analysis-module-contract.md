# 0005: חוזה מודול ניתוח: פרמטרים, חלוקה, תוצאה, תור ורישום (Issue #77)

תאריך: 06/12/2026 · לבחינה מחדש: כשמגיע מודול שלא נכנס לשלב batched אחד (מידול נושאים), או כשהממשק
צריך רשימה דינמית של מודולים.

מסמכים קודמים: `docs/adr/batch-pipeline-engine.md` (ADR 0002), `docs/adr/result-store-resume.md` (ADR 0003),
`docs/requirements/jobs.md`.

- **תלוי ב-PR #81, שעוד לא מוזג:** זהות הדאטהסט נשענת על `docs/adr/dataset-upload.md` (ADR 0004) ועל טבלת
  `datasets`, שנמצאים בו. PR #92 ימוזג רק אחריו, אחרת ההפניות לא מצביעות על שום דבר ב-main.
- **מחליף חלק מ-ADR 0003, החלטות 6 ו-7:** `RunMetadata` מקבל `config` (פרמטרים ו-provenance), כך שהתצורה לא
  נמצאת רק ב-`processor_id`. metadata תקין ושונה נדחה ב-`RunMetadataMismatchError` (החלטות 5 ו-7 כאן).
  ADR 0003 לא משתנה כאן. ההתאמה שלו שייכת ל-#13.

## הקשר

הפלטפורמה משווה אוכלוסיות של כותבים, והרחבה היא דרישה: ניתוח חדש נוסף כשמממשים ממשק ונרשמים, בלי
לגעת במודולים אחרים. המנוע, השמירה וריצות הרקע קיימים, ו-`JOB_TYPES` עדיין ריק. חסרה הגדרה אחת של מודול
ניתוח, שלפיה השאלון (#16) והרגשות יתחברו, ו-#73 יתעד.

## החוזה בקצרה

מודול ניתוח מספק:

1. **הצהרה** `MODULE: AnalysisModule`: שם, גרסה, מודל פרמטרים, חלוקה לקבוצות וסכמת תוצאה.
2. **`build_processor(params) -> Processor`**: יוצר פונקציה שמעבדת קבוצה אחת לטבלת תוצאה.
3. **handler** `tasks.run(context)`: מאמת פרמטרים, מאתר את הדאטהסט וקורא ל-`run_analysis`.
4. **שורה ב-`JOB_TYPES`**: ה-handler, התור וה-timeout.
5. **רשומה ב-`FEATURES`** ו-`require_feature` ב-router, כדי שאפשר יהיה לכבות אותו (החלטה 9).

כל השאר משותף: `run_analysis` בודק את ה-metadata, בונה את ה-processor ומריץ את `run_pipeline`. `run_job` מנהל
סטטוס, heartbeat, fencing ו-resume. מחוץ לתיקייה שלו, מודול מוסיף רק שורה ב-`JOB_TYPES` ורשומה ב-`FEATURES`.

"חייב" ו"אסור" הם חלק מהחוזה. "מומלץ" ו"דוגמאות" לא מוסיפים דרישות.

## החלטה

1. **`AnalysisModule` הוא אובייקט הצהרה, לא מחלקת אב.** frozen dataclass ב-`shared/analysis.py`. כל מודול
   חייב להגדיר מופע אחד, `MODULE`, ב-`<module>/constants.py`. אסור שההצהרה תייבא ספריות ML, כי ה-API וה-light
   workers טוענים אותה.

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

   `__post_init__` בודק את ההצהרה כדי שטעות תיכשל ב-import: עמודות הזהות (החלטה 4), בלי שמות כפולים,
   `batch_size > 0`, וב-`AUTHOR` `authors_per_batch > 0`. ב-`POST`, `authors_per_batch` הוא `None`.

2. **פרמטרים.** `params_model` חייב לרשת מ-`AnalysisParams`, ולכן תמיד כולל `dataset_id` (ה-id במסד) ודוחה שדות
   לא מוכרים. ה-endpoint חייב לאמת את הפרמטרים ואת הדאטהסט (החלטה 6) לפני `runner.enqueue`, כך שריצה שגויה לא
   נכנסת לתור. ה-handler מאמת שוב את `context.params`, שמגיע כ-JSON משורת ה-job, עם `parse_run_params`.

3. **החלוקה לקבוצות היא תצורה של המודול, לא פרמטר של החוקר.** המודול קובע `batch_unit` (`POST` או `AUTHOR`),
   `batch_size` ו-`authors_per_batch`. הם נשמרים ב-`RunMetadata`, ולכן resume דוחה גדלים אחרים.
   - **אותה תוצאה לכל גודל:** התוצאה של כל יחידה (פוסט או כותב) לא תלויה בגבולות הקבוצה. הבדל מספרי קטן,
     למשל מ-padding, מותר רק אם המודול מתעד אותו ובודק אותו.
   - **משך ו-fencing:** ה-fencing מבוסס על זמנים ולא על נעילה (`jobs.md`). worker שלא כתב heartbeat 5 דקות
     נעצר רק ב-`report_progress` הבא: אחרי batch, או לפני ה-batch החדש הראשון (#236). ניסיון חדש אפשרי אחרי 15 דקות. לכן כל batch חייב
     להסתיים בפחות מ-10 דקות. הבדיקה הראשונה באה אחרי `build_processor`, ולכן גם הוא חייב
     לעמוד במגבלה. זו הנחה שנמדדת, לא משהו שהמנוע אוכף. בדרך כלל ה-heartbeat ממשיך לרוץ
     ב-thread משלו גם בזמן טעינת המודל, והמגבלה חשובה רק כשכתיבת ה-heartbeat נכשלת.

4. **סכמת התוצאה מפורשת וקבועה למודול**, לכל הריצות שלו. שינוי בסכמה חייב להעלות `version`.

   | עמודה | חובה | טיפוס | nullable |
   |---|---|---|---|
   | `author_id` | תמיד | `pa.string()` | `False` |
   | `post_id` | ב-`POST`. ב-`AUTHOR` מותרת | `pa.string()` | `False` |
   | כל עמודה אחרת | לפי המודול | כל טיפוס | מותר |

   - **כמה שורות ליחידה מותרות.** אין חובה לשורה אחת לכל כותב או פוסט.
   - **בדיקה בכל batch, לפני השמירה:** `table.schema.equals(module.result_schema, check_metadata=False)`
     ו-`null_count == 0` בעמודות הזהות, כי pyarrow לא אוכף `nullable=False`. כשל זורק `ValueError`, כי זה באג
     במודול. טבלה ריקה תקינה רק בסכמה המוצהרת (`result_schema.empty_table()`, ADR 0003, החלטה 8). ה-metadata
     של סכמת Arrow לא נבדק ולא נושא provenance.
   - **פלט שאפשר לפרש:** המודול חייב לשמור את מה שצריך כדי לפרש את התוצאה, למשל הסתברות לכל תווית ולא רק
     התווית שנבחרה. ערך נגזר הוא עמודה נוספת, ולא מחליף את המקור שלו. אין חובה לשמור תשובת ספק גולמית.
   - **ציונים הם הערכות מחקריות** של תכונות בטקסט, ולעולם לא אבחנה. מסמכי המודול והממשק חייבים לומר זאת.
   - ייחודיות שורות, טווחי ערכים וקשרים בין עמודות נבדקים במודול עצמו.

5. **שחזוריות.** `processor_id` נגזר מ-`name@version`. `run_analysis` ממלא את `RunMetadata.config` (שדה חדש,
   `dict[str, JsonValue]`, ברירת מחדל `{}`) כך:
   `{"params": params.model_dump(mode="json"), "provenance": <מה שהמודול מעביר>}`.
   - **כלל:** כל מה שמשפיע על הפלט וידוע לפני הריצה חייב להופיע ב-`version`, ב-`params` או ב-`provenance`.
     resume לא מזהה שינוי במשהו אחר. `params`, כולל שם המודל שהחוקר ביקש, נשמרים אוטומטית.
   - **ב-`provenance` רק ערכים שידועים לפני הריצה וזהים בכל ניסיון:** revision של מודל מקומי (commit hash,
     לא ענף או תג), גרסת פרומפט, וגרסת הגדרת שאלון שלא משתנה אחרי שפורסמה. ה-Store משווה ב-resume את כל
     `RunMetadata`, כולל `config`, בשוויון. לכן ערך מתשובה של ספק אסור שם: הוא היה מכשיל את ה-resume.
   - **מה שהספק מדווח** (המודל שענה בפועל) נשמר בתוצאה, בעמודה nullable `model_reported`. מודול עם ספק
     חיצוני חייב לשמור אותו כשהספק מחזיר אותו.
   - **alias צף מותר, עם מגבלה:** מבקשים גרסה נעוצה אם הספק מציע אותה. מודל free של OpenRouter, למשל, הוא
     alias, והמודל שמאחוריו יכול להתחלף בין בקשות, גם באמצע ריצה. ריצה כזו לא ניתנת לשחזור מדויק,
     ו-resume לא מזהה את ההחלפה. `model_reported` מראה מה ענה. מסמכי המודול חייבים לציין את המגבלה.
   - **זהות הדאטהסט:** `RunMetadata.dataset_id` הוא שם התיקייה ב-`storage_dir` (`datasets/<uuid hex>`, ADR 0004,
     החלטה 3). התיקייה לא משתנה אחרי שנכתבה, ולכן היא מזהה בדיוק את הקבצים שנקראו.

6. **דאטהסט: `resolve_dataset` אחת, בתחום הדאטהסטים.** #13 מוסיף ל-`datasets/service.py`
   `resolve_dataset(session, project_id, dataset_id) -> Path`. היא קוראת ל-`DatasetDAO(session).get` ומחזירה
   `settings.data_dir / dataset.storage_dir`. אם הדאטהסט לא קיים, או שייך לפרויקט אחר, היא זורקת
   `DatasetNotFoundError`. מפרויקט אחר נחשב לא קיים, כמו `job_not_found`.
   - **ה-endpoint** קורא עם ה-session של הבקשה, לפני `runner.enqueue`, ל-`get_dataset` (אותה בדיקה, ומחזירה את
     שורת הדאטהסט), כי הוא צריך את השם לכותרת הריצה. הוא מעביר את הכותרת ל-`enqueue` ב-`title` (#133,
     [`jobs.md`](../requirements/jobs.md)).
   - **ה-handler** קורא לה שוב, ב-session קצר משלו ועם `context.project_id`, כי הדאטהסט יכול להפוך ללא זמין
     עד ההרצה או עד ה-resume.
   - אסור למודול לאתר דאטהסט בדרך אחרת. `run_analysis` מקבל תיקייה, ולא פונה למסד.

   **שגיאות** (כולן `AppError`. ב-worker, `run_job` שומר ב-job רק את `code` ואת `message`):

   | מצב | איפה | HTTP | `code` | מקור |
   |---|---|---|---|---|
   | פרמטר לא תקין | endpoint | 422 | `validation_error` | קיים, `error_handlers.py` |
   | לא חבר בפרויקט | endpoint | 403 | `project_access_denied` | קיים, `projects.dependencies` |
   | דאטהסט לא קיים או מפרויקט אחר | endpoint ו-worker | 404 | `dataset_not_found` | חדש, `datasets/exceptions.py` (#13) |
   | מגבלת ריצות פעילות / התור לא זמין | endpoint | 409 / 503 | `active_job_limit_reached` / `queue_unavailable` | קיים, `runner.enqueue` |
   | config שונה ב-resume | worker | 409 | `run_config_changed` | `RunConfigChangedError`, `shared/exceptions.py` (#13) |

   הפניה שהמודול בודק בעצמו, למשל שאלון שלא קיים, מקבלת `AppError` של המודול (404 `<x>_not_found`).

7. **`run_analysis` מריץ שלב batched אחד, לכל המודולים** (#13, `shared/analysis.py`):

   ```python
   def run_analysis[P: AnalysisParams](
       module: AnalysisModule,
       params: P,
       dataset_dir: Path,
       provenance: dict[str, JsonValue],
       build_processor: Callable[[P], Processor],
       run_dir: Path,
       report_progress: ReportProgress,
   ) -> RunSummary: ...
   ```

   1. בונה `RunMetadata` מההצהרה, משם התיקייה ומה-config.
   2. פותח `ParquetResultStore(run_dir, metadata)`. metadata שונה נדחה כאן, לפני שמודל או ספק נטענים.
   3. קורא ל-`build_processor(params)`, פעם אחת לכל ניסיון.
   4. בונה `ParquetDAO(dataset_dir, module.batch_size)` ואת המקור לפי `batch_unit`.
   5. עוטף את ה-processor בבדיקת הסכמה (החלטה 4), וקורא ל-`run_pipeline` עם
      `on_batch_done=lambda done: report_progress(done, total)`. פעם אחת, לפני ה-batch הראשון שעוד לא נשמר, הוא
      נקרא גם עם `starts_new_batches=True` (#236), כדי שהזמן שנותר יחושב רק מה-batches שהניסיון הזה עיבד. `total` הוא `dao.num_batches()` ב-POST, וב-AUTHOR
      מספר האינדקסים `author_seq // authors_per_batch` של הכותבים שמנותחים (#221), כי אינדקס בלי כותב עם פוסטים
      לא מגיע ל-batch.

   - **אין בה התניה לפי מודול,** ו-`run_pipeline` לא משתנה. `P` גנרי, כדי ש-`build_processor` יקבל את מודל
     הפרמטרים של המודול.
   - **fencing:** `report_progress` זורק `JobSupersededError` כש-worker כבר לא רשאי לכתוב. אסור לתפוס את
     השגיאה.
   - **resume:** אותו job id, אותם `params` שמורים ואותה תיקייה (`data/results/job_{id}`). לכן נוצר אותו
     `RunMetadata`, ו-`run_pipeline` מדלג על כל batch שיש לו part.
   - **metadata שונה:** ה-Store זורק `RunMetadataMismatchError(ValueError)` רק כשה-metadata השמור תקין ושונה, למשל
     אחרי העלאת `version`. `run_analysis` הופך אותה ל-`RunConfigChangedError`, והריצה נכשלת עם הסיבה. resume של
     אותו job ייכשל שוב, ולכן מתחילים ריצה חדשה. metadata פגום עובר הלאה כ-`ValueError`, ולא מוצג כשינוי תצורה.

8. **`JOB_TYPES` הוא הרישום היחיד, וקבצי המודול מופרדים לפי מי טוען אותם.** כל מודול מוסיף ב-`jobs/constants.py`
   `"<MODULE.name>": JobTypeConfig(handler="src.<module>.tasks.run", queue=..., timeout_seconds=...)`.
   - המפתח חייב להיות `MODULE.name`.
   - **התור:** `light` לעבודה שמחכה לשירות חיצוני, `heavy` למודל מקומי שמעסיק את המעבד.
   - **ה-handler הוא מחרוזת import:** `jobs` לא מייבא מודולי ניתוח, ו-light worker לא טוען ספריות ML.
   - כל מודול חייב לבדוק ש-`JOB_TYPES[MODULE.name].handler` מצביע על ה-`tasks.run` שלו.

   | קובץ | תוכן | נטען ב- |
   |---|---|---|
   | `constants.py` | `MODULE`, `result_schema`, revisions וגרסאות | API ו-worker |
   | `schemas.py` | `<X>RunParams(AnalysisParams)` | API ו-worker |
   | `router.py`, `service.py` | endpoint ו-`start_run`: `get_dataset` ואז `runner.enqueue` עם `title` | API בלבד |
   | `tasks.py` | `run(context)`: פרמטרים (`parse_run_params`), `resolve_dataset`, `run_analysis` | worker בלבד |
   | `processor.py` | `build_processor(params)`: טוען מודלים או ספק | worker בלבד |

   אסור ש-`router.py` ו-`service.py` ייבאו את `tasks.py` או את `processor.py`, כדי שה-API לא יטען torch.

9. **כל מודול הוא פיצ'ר שאפשר לכבות** (#196, נוסף ב-20/12/2026). כל מודול ניתוח, וכל פיצ'ר אופציונלי אחר,
   חייב להירשם ב-`FEATURES` (`features/constants.py`) עם `key`, שם, תיאור, ה-job types שלו ב-`job_types`, ההגדרות
   שהוא צריך ב-`required_settings`, בדיקת מוכנות אופציונלית ב-`ready_check` (נתיב import לפונקציה שמחזירה סיבה או
   `None`, למשל בשאלונים: האם יש מודל שיכול לענות), ושלב הכנה אופציונלי (`FeatureSetup`: job type בלי פרויקט וגרסה). המצב נשמר
   בטבלת `features`, ואדמין משנה אותו במסך או ב-`python -m src.features.cli`.
   - **הכלל, זהה לכל פיצ'ר:** ה-routes, הדפים והורדת התוצאות צריכים רק שהפיצ'ר דלוק. התחלת ריצה חדשה, המשכת
     ריצה, ו-enqueue של ה-job types שלו צריכים שהוא דלוק ומוכן. כך תוצאות ישנות נשארות קריאות כשהפיצ'ר מחכה,
     למשל אחרי revision חדש של מודל או כשמודל השפה עוד יורד.
   - **ה-router** של המודול מקבל `dependencies=[Depends(require_feature("<key>"))]`: כבוי מחזיר 404
     `feature_disabled`.
   - **`create_job` ו-`resume_job`** דוחים job type של פיצ'ר כבוי (404) או לא מוכן (409 `feature_not_ready`, עם
     הסיבה), בלי שהמודול יעשה משהו. **`export_results`** (ההורדה הכללית של תוצאות ריצה) דוחה רק פיצ'ר כבוי.
     **עצירה** ו**ביטול** לא בודקים את הפיצ'ר בכלל: הם רק מקטינים עבודה ולא חושפים תוצאות, ואדמין שכיבה
     פיצ'ר באמצע ריצה חייב עדיין להיות מסוגל לעצור אותה.
     רשימת הריצות של פרויקט ממשיכה להציג ריצות ישנות של פיצ'ר כבוי: רשימה לא חושפת תוצאות, וההיסטוריה נשארת שלמה.
   - **פעולה אחרת שצריכה את מה שהפיצ'ר דורש** בודקת `features.status.require_usable` בעצמה, למשל שליחת מייל
     לאיפוס סיסמה.
   - **בממשק** פריט התפריט וה-routes של המודול נושאים את ה-`key`, ונעלמים כשהוא כבוי. כשהוא דלוק ולא מוכן, כפתור
     הריצה החדשה מושבת ומוצגת הסיבה (`useNotReadyReason`).
   - **כיבוי רק מסתיר.** אסור למחוק נתונים או לעצור שירותים כשמכבים. הדלקה מחזירה הכול.
   - **שלב הכנה** רץ כ-job רגיל, וקורא בסופו ל-`features.service.record_setup_done`. ה-API לא נוגע ב-Docker.
   - **חריג מכוון בכיוון התלויות:** הרישום ב-`features/constants.py` מייבא מהמודול את מה שההכנה מתקינה (ברגשות
     `MODELS_VERSION` מ-`emotions/constants.py`), והמודול מייבא את `features`. כך ה-revisions מוגדרים במקום אחד.
     אין כאן import מעגלי: `constants.py` של מודול לא מייבא את `features`.
     כשמה שההכנה מתקינה משתנה (revision חדש של מודל), משנים את ה-`version`, והפיצ'ר חוזר ל"צריך הכנה".

## דוגמה: מודול חדש

`example` נותן ציון לכל פוסט. זה פסאודו-קוד: השמות והחתימות מחייבים, ו-`...` הוא הקוד של המודול. ה-endpoint
ב-`router.py` רק קורא ל-`start_run`.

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

# src/example/service.py
def start_run(session: Session, access: ProjectAccess, params: ExampleRunParams) -> Job:
    dataset = get_dataset(session, access.project_id, params.dataset_id)
    title = f"Example{JOB_TITLE_SEPARATOR}{dataset.name}"  # how the Runs screens name the run
    return runner.enqueue(session, access, MODULE.name, params, title=title)

# src/example/processor.py: worker only, heavy imports go here
def build_processor(params: ExampleRunParams) -> Processor:
    model = ...  # loaded once per attempt, at MODELS' revision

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
    params = parse_run_params(ExampleRunParams, context.params, context.run_dir)
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)
    run_analysis(
        MODULE, params, dataset_dir=dataset_dir, provenance={"models": MODELS},
        build_processor=build_processor, run_dir=context.run_dir,
        report_progress=context.report_progress,
    )

# src/jobs/constants.py: the only change outside the module, inside JOB_TYPES
    "example": JobTypeConfig(
        handler="src.example.tasks.run", queue=JobQueue.HEAVY, timeout_seconds=12 * 3600
    ),
```

**השאלון (#16)** הוא `AUTHOR` בתור `light`, עם שורה לכל כותב ופריט שאלון, כך שכל השאלונים חולקים סכמה
אחת:

```python
class QuestionnaireRunParams(AnalysisParams):
    questionnaire_id: str
    provider: str
    model: str
    posts_per_author: int                    # 20 by default, up to 80 (320 with long text, #312)
    min_words: int | None                    # 30 by default, 1 to 1,000; a run without it used 100
    reasoning: ReasoningLevel | None         # low, medium or high; only what the model offers (#312)
    text_per_author: TextSize | None         # standard or long (#312)

RESULT_SCHEMA = pa.schema([
    pa.field("author_id", pa.string(), nullable=False),
    pa.field("item_id", pa.string(), nullable=False),
    pa.field("status", pa.string(), nullable=False),  # why there is a score, or none
    pa.field("score", pa.int8()),            # null unless status is "answered"
    pa.field("post_ids", pa.list_(pa.string()), nullable=False),  # the posts sent to the LLM
    pa.field("provider", pa.string()),       # null when the author was not sent
    pa.field("model_reported", pa.string()), # the name in the provider's answer
])
```

ה-`provenance` שלו: השאלון המלא, הגרסה וה-sha256 של הפרומפט, מגבלות הטקסט, ההגדרות שנשלחות לספק,
המזהה המשותף של המודל (`model_id`) וה-digest שלו. Ollama מקומי, ולכן ה-digest מזהה את המשקולות. ספק חיצוני
לא חושף אותן, ולכן אצלו ה-digest ריק, ומה שענה בפועל נשמר לכל כותב בעמודה `model_reported`.

השאלון נשמר במלואו כדי שהציונים יחושבו תמיד לפי השאלון שהריצה השתמשה בו, גם אם ההגדרה שלו משתנה אחר כך.

**מגבלה ידועה:** פוסטים הם קלט לא אמין. פוסט שמכתיב תשובות יכול לשנות את הציונים של הכותב שלו, גם כשהפרומפט
אוסר על כך (#188), אבל לא של כותבים אחרים. לכן ספק LLM לא נותן למודל כלים (tools), והתשובה נקראת רק
כתוויות מהסולם.

**ההמתנה לתור של Ollama** (`OLLAMA_NUM_PARALLEL` מקומות לכל הריצות יחד) לא נכללת ב-10 הדקות של החלטה 3 ואין לה מגבלה. ריצה
שבוטלה בזמן ההמתנה נעצרת רק אחרי הכותב הנוכחי.

**סנטימנט ורגשות** הם `POST` בתור `heavy`. כל 28 ההסתברויות `emotion_<label>` נשמרות לצד עמודות
`ekman_<group>` הנגזרות. ה-`provenance` הוא ה-revision של כל מודל.

## חלופות שנדחו

- **מחלקת אב שמצהירה ומריצה** (כמו ב-4CAT): הקוד שמריץ טוען ספריות ML, וה-API לא רשאי לטעון אותן. מאותה
  סיבה `build_processor` הוא לא שדה של `AnalysisModule`.
- **רישום מודולים לצד `JOB_TYPES`, או תור בתוך `AnalysisModule`:** שני מקורות לאותו שם ולאותו תור.
- **processor שה-handler בונה לפני `run_analysis`:** resume עם config שונה היה טוען מודל ורק אחר כך נכשל.
- **הגרסה שהספק מדווח בתוך `provenance`:** משתנה בין תשובות, ולכן הייתה מכשילה כל resume.
- **מודל Pydantic לתוצאה:** אסור אובייקט Pydantic לכל שורה (`backend/AGENTS.md`). הסכמה היא `pa.Schema`,
  ונבדקת פעם אחת לכל batch.
- **סכמה לכל ריצה** (עמודה לכל פריט שאלון): ה-parts של מודול אחד לא היו מתאחדים.
- **hash של התצורה ב-`processor_id`, או provenance ב-metadata של Arrow:** לא קריא, או מקור אמת שני לצד
  `metadata.json`.

## השלכה

**#13 מוכן כש:**
- `AnalysisParams`, `AnalysisModule`, `run_analysis`, `parse_run_params`, `RunMetadata.config`,
  `RunMetadataMismatchError` ו-`RunConfigChangedError` קיימים כמתואר בהחלטות 1, 2, 5 ו-7.
- `resolve_dataset` ו-`DatasetNotFoundError` קיימים ב-`datasets/` (החלטה 6), אחרי ש-#81 מוזג.
- `docs/adr/result-store-resume.md`, החלטות 6 ו-7, מפנה למסמך הזה בעניין `config` ו-`RunMetadataMismatchError`.
- יש בדיקות ל:
  - POST, AUTHOR, ו-resume שמדלג.
  - metadata שונה (`run_config_changed`) בלי קריאה ל-`build_processor`, ו-`metadata.json` פגום שלא מסווג
    כשינוי תצורה.
  - סכמה לא תואמת, null בעמודת זהות, והצהרה שגויה.
  - דאטהסט חסר ודאטהסט מפרויקט אחר.
  - params שמורים שלא עוברים אימות: `run_config_changed` רק כשהם ה-params שב-`metadata.json`, אחרת `ValidationError`.
- נבדק מול `Heartbeat` (`jobs/tasks.py`) שהמגבלה בהחלטה 3 מכסה גם את הבדיקה הראשונה, שמגיעה אחרי
  `build_processor` וה-batch הראשון.
- `run_analysis` נבדק מקצה לקצה דרך `run_job` עם מודול לבדיקות בלבד (`tests/jobs/analysis_example.py`), במקום
  מודול אמיתי כמו ב-AC של #13. המודול האמיתי הראשון, השאלון (#16, PR #112), מתחבר ל-`run_analysis` אחרי #13.

**מודול (#16, רגשות) מוכן כש:** הקבצים והשורה ב-`JOB_TYPES` מהחלטה 8 קיימים, והוא רשום ב-`FEATURES` (החלטה 9). מזהים בגרסה בלתי משתנה,
ו-`model_reported` בספק חיצוני (החלטה 5). ה-endpoint בודק את הדאטהסט לפני `enqueue`. יש בדיקות ל-processor
(עם ספק או מודל מדומה) ולרישום ב-`JOB_TYPES`. נמדד ש-`build_processor` וכל batch עומדים במגבלה של החלטה 3.

**עוד:**
- **הוחלט ב-#13:** resume אחרי deploy ששינה את `params_model` נכשל כ-`run_config_changed` ולא כ-`internal_error`.
  אם ה-params השמורים עדיין עוברים אימות, `run_analysis` מזהה את השינוי בהשוואת ה-metadata (החלטה 7). אם לא,
  `parse_run_params` זורקת `RunConfigChangedError` רק כשהם זהים ל-params ב-`metadata.json` של הריצה. בכל מקרה
  אחר, כולל ריצה שעוד לא כתבה `metadata.json` ו-`metadata.json` פגום, נשארת `ValidationError` ומוצגת
  כ-`internal_error`. תיקיית ריצה שנדחתה נשארת על הדיסק, בלי ניקוי ב-#13.
- **#73** מתעד את המסמך כמדריך למודול חדש, ומעדכן את `docs/team-guide.md` ("Adding a module, a model or
  a provider") כך שיפנה אליו.
- **סיכון:** שינוי בקוד שמשפיע על הפלט בלי להעלות `version`. resume יערבב אז פלטים, ובדיקת הסכמה תתפוס את
  זה רק אם הסכמה השתנתה. ההגנה היא הכלל בהחלטה 5 וה-review.

## תוספת (#185): אילו כותבים הריצה מנתחת

FR-7 ו-FR-8: חוקרת בוחרת אילו אוכלוסיות לנתח, ומכל אחת את כולה או מדגם אקראי בגודל שבחרה. מודל מקומי
צריך עשרות שניות לכותב, ולכן ריצה על אלפי כותבים בלי זה נמשכת ימים.

- **הבחירה ב-`AnalysisParams`, לא במודול.** שני שדות אופציונליים: `populations`, רשימה של
  `PopulationChoice(population, authors)`, ו-`sample_seed`. `population` הוא `None` לכותבים בלי אוכלוסייה,
  ו-`authors` הוא `None` לכל הכותבים של האוכלוסייה. בלי `populations` הריצה מנתחת את כל הכותבים, כמו קודם.
  אוכלוסייה שלא ברשימה לא מנותחת. כך כל מודול, `POST` או `AUTHOR`, מקבל את הבחירה בלי קוד משלו.
- **`run_analysis` מסנן לפני העיבוד.** `choose_authors` מחזירה את ה-`author_seq` שנבחרו, וה-batch source
  קורא רק את הפוסטים שלהם. ב-`AUTHOR` מספר ה-batch נשאר `author_seq // authors_per_batch`. ב-`POST` המספור
  וה-total סופרים רק את הפוסטים של הכותבים שנבחרו.
- **ה-seed נקבע ב-`runner.enqueue`** כשיש מדגם ואין seed, ונשמר ב-params של ה-job. לכן resume וניסיון חוזר
  מגרילים את אותם כותבים, וה-params שבהורדות (`describe_run`) מראים מה נבחר. המדגם של כל אוכלוסייה מוגרל
  מ-seed משלה (`"{seed}:{population}"`), כך שהוספה או הסרה של אוכלוסייה אחרת לא משנה אותו. המדגם מוגרל רק
  מכותבים שיש להם פוסטים, כי כותב בלי פוסטים לא מנותח, ומדגם שהגריל אותו היה יוצא קטן ממה שביקשו. ריצה חדשה
  מקבלת seed חדש, ולכן לא חוזרת על המדגם של ריצה קודמת.
- **ריצות ישנות.** כשהשדות לא בשימוש הם לא נכתבים ל-params, כך ש-resume של ריצה שהתחילה לפני השינוי לא
  נכשל כ-`run_config_changed`.
- **אוכלוסייה בלי כותבים נכשלת.** אם לאוכלוסייה שנבחרה אין אף כותב עם פוסטים (שם שגוי, או אוכלוסייה שכל
  הפוסטים שלה סוננו), `run_analysis` נכשלת ב-`population_without_authors` לפני שהמודל נטען, ולא מסתיימת
  בהצלחה בלי לנתח אף אחד. הבדיקה ב-`run_analysis` ולא ב-endpoint, כדי שכל מודול יקבל אותה.
- **בטפסים (#253):** החלק המשותף "What to analyze" (`frontend/src/shared/RunScopeSection.tsx`) מציע את
  הבחירה, ואת התאריכים והשפות של #252, לכל טופס ריצה. הוא מקבל רק דאטהסט ובחירה, ו-`useRunScope` נותן לטופס
  את ה-params. טופס הרגשות היה הראשון שהשתמש בו, וטופס השאלונים משתמש בו גם הוא.

## תוספת (#252): אילו פוסטים הריצה קוראת

חוקרת שצריכה שנה אחת מדאטהסט של 16.8 מיליון פוסטים, או שפה אחת, לא צריכה לעבד את כולו. סינון לפני
ריצה הוא פרמטר של הריצה, לא ניקוי (`docs/team-guide.md`).

- **המסננים ב-`AnalysisParams`, לא במודול.** שדה אופציונלי `post_filters`, רשימה של `PostFilter`: union
  מובחן לפי `kind`. פוסט נקרא רק אם הוא עומד בכל המסננים. בלי `post_filters` הריצה קוראת כל פוסט, כמו
  קודם. שני המסננים הראשונים:
  - `date_range`: `first_day` ו-`last_day`, ימי UTC של `created_at`, כולל שני הקצוות. קצה אחד יכול להיות
    פתוח, לא שניהם, ו-`first_day` לא אחרי `last_day`.
  - `languages`: `lang` אחד מהקודים, בלי רווחים מסביב לערך שבדאטהסט (`"en "` הוא `en`).
- **הסינון בשאילתה, לפני כל processor.** `PostSelection` הוא הכותבים שנבחרו והמסננים. `ParquetDAO` מקבל
  אותו ב-`iter_post_batches`, ב-`num_batches` וב-`count_selection`, ו-`list_author_populations` מקבלת את
  המסננים. כל מסנן הוא תנאי SQL אחד על עמודות הפוסט הקנוניות, על `posts.parquet` לבד ולפני כל join. ה-SQL
  קבוע, וכל ערך שהחוקרת בחרה נקשר כפרמטר.
- **הוספת מסנן היא מחלקה אחת ובדיקות שלה.** מחלקה שיורשת מ-`PostFilterBase` (`shared/post_selection.py`),
  עם `kind: Literal[...]` ו-`predicate()` שמחזירה את התנאי ואת ערכיו, ושורה ב-union `PostFilter`. מודולים,
  batch sources ו-`run_analysis` לא משתנים. מסנן שקורא עמודה אופציונלית מצהיר עליה ב-`mapped_column`
  (`languages`: `lang`), ודאטהסט שלא מיפה אותה דוחה אותו ב-422 `filter_column_not_mapped`. עמודה כזו
  קיימת תמיד, אבל ריקה, ומסנן עליה היה מחזיר אפס פוסטים בלי להסביר למה.
- **הצירוף עם אוכלוסיות ומדגמים, לפי הסדר:** מסננים, אוכלוסיות, מדגם. `choose_authors` מקבלת רק כותבים
  שיש להם פוסט שעובר את המסננים, ולכן מדגם מוגרל רק מהם (לאישור נועה), ואותו seed מגריל אותם כותבים
  ב-resume. אוכלוסייה שנבחרה ואין בה כותב כזה נכשלת ב-`population_without_authors`. כל כותב שנבחר מנותח רק
  על הפוסטים שעברו את המסננים.
- **ה-total:** ב-`POST` מספר ה-batches של הפוסטים שנבחרו. ב-`AUTHOR` מספר האינדקסים
  `author_seq // authors_per_batch` שיש בהם כותב עם פוסט שנבחר.
- **בדיקה לפני התור, לכל מודול.** `runner.enqueue` בודק כל `AnalysisParams` שבוחר אוכלוסיות או מסנן
  פוסטים, ליד `with_sample_seed`, לפני שנרשם או נכנס לתור משהו: דאטהסט שלא קיים (404), עמודה שלא מופתה
  (422), אוכלוסייה שנבחרה, במלואה או כמדגם, בלי כותב עם פוסט שעבר (422 `population_without_authors`),
  ומסננים שלא משאירים אף פוסט (422 `selection_without_posts`). מדגם שומר לפחות כותב אחד מאוכלוסייה שיש בה
  כותבים, ולכן מספיק לבדוק את האוכלוסיות במלואן. ריצה על כל הפוסטים של כל הכותבים לא נבדקת: דאטהסט בלי
  פוסט שנשמר נדחה כבר בהעלאה (`no_posts_kept`). הבדיקה ב-`run_analysis` (#185) נשארת, בשביל ריצות שנכנסו
  לתור לפני הבדיקה הזו.
- **הספירה נשמרת.** `run_analysis` בוחרת את הכותבים וסופרת את הבחירה (`count_selection`) לפני שה-Store
  נפתח, כלומר לפני צעד 2 בהחלטה 7, ושומרת אותה ב-`RunMetadata.selection`: כותבים ופוסטים, בסך הכול ולכל
  אוכלוסייה, אחרי ההגרלה. resume לא משווה את `selection` (`RunMetadata.is_same_run`): היא נגזרת משאר
  ה-metadata, ו-`metadata.json` מלפני #252, שאין בו ספירה, חייב להמשיך. ריצה כזו נשארת בלי ספירה. רשימת
  הריצות (`GET /jobs`) מחזירה את הספירה ב-`selection`.
- **ספירה לפני ריצה.** `POST /api/projects/{project_id}/datasets/{dataset_id}/selection-count` מקבל
  `post_filters` ו-`populations` (שמות, בלי גודל מדגם), באותם מודלים, ומחזיר כותבים ופוסטים בסך הכול ולכל
  אוכלוסייה, בסדר שנבחר. זה בדיוק מה שריצה בלי מדגם קוראת. #253 ו-#187 תוחמים בו מדגם ומעריכים עלות.
- **ימים ושפות לפני ריצה (#253).** `GET /api/projects/{project_id}/datasets/{dataset_id}/post-scope` מחזיר
  `first_post_day` ו-`last_post_day`, ימי UTC של `created_at` כמו ב-`date_range`, ו-`languages`:
  `[{language, posts}]`, מהשפה עם הכי הרבה פוסטים, כפי שהמסנן משווה אותן: בלי רווחים מסביב, בלי ערכים
  ריקים ובלי קודים ארוכים מ-35 תווים, שמסנן לא מקבל. `languages` הוא `null` כשהדאטהסט לא מיפה `lang`, כי
  מסנן `languages` נדחה בו. הכול בשאילתת DuckDB אחת על `posts.parquet`
  (`ParquetDAO.read_post_scope`), ולכן גם דאטהסט ישן מקבל אותם בלי מיגרציה. בדיקת הגישה כמו ב-`selection-count`
  (404 `dataset_not_found`). טופס ריצה תוחם בהם את התאריכים ומציע את השפות, כל אחת עם מספר הפוסטים שלה.
- **ריצות ישנות.** `post_filters` שלא בשימוש לא נכתב ל-params, כך שה-params של ריצה מלפני #252 נשמרים
  בדיוק כפי שהיו, ו-resume ו-`same_run_active` לא משתנים.
- **עוד לא קיים:** שלב finalize עם `dataset()` (#251) וערכת חוזה למודולים (#250). כשיגיעו, הם יקראו דרך
  אותה `PostSelection`.

## תוספת: ספקי LLM חיצוניים (#240, 28/12/2026)

- **התוצאה שומרת מי ענה.** לשאלון נוספו העמודות `provider` ו-`model_reported`, שתיהן nullable, והגרסה שלו
  עלתה מ-1 ל-2. תוצאות של גרסה 1 נשארות קריאות: הסיכום, הרשימה והייצוא מתייחסים לעמודה חסרה כאל ריקה.
  ריצה של גרסה 1 שלא הסתיימה לא ממשיכה (`run_config_changed`, החלטה 7).
- **הרשאת ספק היא של ההתקנה.** `LLM_PROVIDERS` ריק כברירת מחדל. ספק שלא ברשימה לא מוצע, וגם ה-API וגם
  ה-worker דוחים אותו, כך שריצה שלו לא ממשיכה אחרי שהוסר.
- **גרסת מודל חיצוני:** שם כמו `openai/gpt-oss-120b` הוא alias (החלטה 5). הספק יכול להחליף גרסה או חברה
  מארחת באמצע ריצה, ו-resume לא מזהה את זה. לכן ריצה כזו לא ניתנת לשחזור מדויק.
- **המפתח שייך לניסיון, לא לריצה.** `JobContext.requested_by` הוא מי שהתחיל או המשיך את הניסיון, לכל סוגי
  הריצות, וה-handler קורא איתו את המפתח. המפתח לא נכנס לעולם ל-`params`, ל-`provenance`, ללוג או לשגיאה.
  גם שגיאות של httpx לא משורשרות, כי הן מחזיקות את הבקשה עם הכותרות שלה.
- **עשר הדקות של החלטה 3:** קריאה אחת לספק חיצוני, כולל כל ההמתנות למגבלות, נמשכת עד 139 שניות, גם כשהספק נתקע באמצע התשובה. כותב אחד
  מקבל לכל היותר 4 קריאות ו-40 שניות המתנה ביניהן, בסך הכול 596 שניות.
- **מגבלות הספק משותפות לכל הריצות על אותו מפתח,** דרך Redis, לפי hash של המפתח. מקום בתור נשמר לפי סדר
  הבקשות, כך ששתי ריצות מתחלפות ואף אחת לא נדחקת. המתנה של יותר משתי דקות בערך נחשבת מכסה שנגמרה.
- **מכסה שנגמרה, אין יתרה, מפתח שנדחה ומפתח חסר** הם ארבע שגיאות נפרדות (`llm_quota_used_up`,
  `llm_no_credit`, `llm_key_rejected`, `llm_key_missing`). ה-processor לא מנסה שוב, הריצה נעצרת (`stopped`,
  #241, בתוספת הבאה), ואפשר להמשיך אותה. כך גם כשהחברה שמריצה את המודל מאחורי OpenRouter עמוסה
  (`llm_model_busy`), וזו לא מגבלה של החשבון. ההמתנה לחברה כזו לא מעכבת ריצות אחרות על אותו מפתח.

- **פוסטים שמסנן התוכן של הספק דחה** מקבלים את הסטטוס `posts_refused` בלי ציון, והריצה ממשיכה: resume היה
  פוגש שוב את אותו כותב. תשובה 403 שלא עוסקת בתוכן עדיין עוצרת את הריצה.
- **תשובה לא תקינה מספק חיצוני נשאלת פעם אחת נוספת,** גם ב-temperature 0, כי מי שעונה יכול להתחלף.

## תוספת: עצירה כשהמכסה נגמרת, והמשך אצל ספק אחר (#241, 28/12/2026)

- **שגיאה שאדם צריך לטפל בה עוצרת את הריצה ולא מכשילה אותה.** היא יורשת מ-`RunStoppingError`
  (`src/exceptions.py`). הקוד המשותף ו-`jobs` מכירים רק את המחלקה הזו, ולא שמות של ספקים או של שגיאות LLM.
  מודול אחר שיש לו שגיאה כזו יורש ממנה, ומקבל את אותה התנהגות.
- **תשובה שהתקבלה לא נזרקת.** `run_pipeline` לא מתחיל batch חדש, מחכה לאלה שכבר נשלחו, שומר את מי שקיבל תשובה,
  ורק אז זורק שגיאה אחת. תקלה אמיתית קודמת לשגיאת עצירה. ההמתנה חסומה בזמן של batch אחד (החלטה 3).
- **`max_in_flight`:** `run_pipeline` יודע לעבד כמה batches במקביל. ברירת המחדל היא 1, ורק ריצה אצל ספק חיצוני
  מעלה אותה (#238, בתוספת הבאה).
  ה-processor רץ ב-thread אחר גם כשיש batch אחד. קריאה מהדאטהסט, שמירה ו-`report_progress` נשארים ב-thread
  הראשי, ולכן יש עדיין כותב אחד לתיקיית הריצה.
- **ממשיכים רק באותו מודל,** אצל אותו ספק או אצל אחר. `JobTypeConfig.resume_options` הוא נתיב import לפונקציה
  של המודול שמחזירה עם מה הריצה יכולה להמשיך. מודול בלי הפונקציה ממשיך כמו קודם. בשאלון אלה המודלים המוצעים עם
  ה-`model_id` של הריצה. גם ה-API וגם ה-worker דוחים מודל אחר.
- **`params` ו-`metadata.json` מתארים איך הריצה התחילה, ולא משתנים.** הספק והמודל של כל ניסיון נשמרים
  ב-`job_attempts` ומגיעים ל-handler ב-`JobContext.llm`.
- **ההשוואה ב-resume:** באותו ספק הכול מושווה כמו קודם. אצל ספק אחר, `llm_options` ו-`model_revision` נלקחים
  מה-metadata השמור, כי הם שייכים לספק שהריצה התחילה איתו, וכל השאר, כולל `model_id`, מחושב ומושווה.
  **המגבלה:** האפשרויות שנשלחו לספק השני לא נשמרות עם הריצה. הן נמצאות בקוד של אותה גרסה.
- **מי ענה:** העמודה `provider` בכל שורת תוצאה. הסיכום ודף התוצאות מציגים את כל הספקים, ובייצוא הציונים יש
  עמודת `provider` לכל כותב.
- **המפתח נקרא מחדש לפני כל כותב.** מפתח שהוסר עוצר את הריצה לפני הכותב הבא, ולא באמצע ניסיונות חוזרים של אותו
  כותב.

## תוספת: כמה בקשות במקביל לספק חיצוני (#238, 29/12/2026)

- **`run_analysis` מקבל `max_in_flight`,** פונקציה שמחזירה כמה batches מותר לעבד עכשיו במקביל, ומעביר אותה
  ל-`run_pipeline`, ששואל אותה לפני כל batch חדש. ברירת המחדל היא 1, ולכן מודול שלא מעביר אותה (רגשות) לא
  משתנה. מודול שמעביר אותה חייב processor שבטוח לקריאה מכמה threads.
- **הספק קובע את המספר,** ב-`LLMProvider.parallel_requests(model, api_key)`. ברירת המחדל היא 1. Ollama
  מחזיר אחד יותר מ-`OLLAMA_NUM_PARALLEL` כשהוא גדול מ-1 (#283), כדי שכותב אחד יחכה למקום שמתפנה. המקומות עצמם משותפים לכל הריצות. ספק חיצוני מחזיר את `LLM_PARALLEL_REQUESTS` (8 כברירת מחדל). הקוד המשותף לא מכיר שמות של ספקים.
- **חשבון בתוכנית חינמית מקבל 1.** תוכנית כזו מתאימה לבקשות ספורות בדקה. עם 8 במקביל חלק מהן היו מחכות
  למקום יותר מהזמן המותר לקריאה, והריצה הייתה נעצרת כאילו המכסה נגמרה. לכן זו פונקציה ולא מספר: ב-Groq רק
  התשובה הראשונה מגלה שהחשבון משלם, והריצה עולה מ-1 למספר שבהגדרה תוך כדי עבודה.
- **כותב שלא נענה בזמן נספר רק אם אף כותב אחר לא קיבל תשובה מאז הבקשה הראשונה שלו,** וכל תשובה מאפסת את
  הספירה. כך כותבים איטיים אצל ספק תקין לא עוצרים את הריצה, וספק שלא עונה לאף אחד כן. אחרי שהספירה הגיעה לגבול היא לא
  מתאפסת: כותב שעוד בדרך ולא נענה בזמן לא נשמר כ-`timed_out`, כדי ש-resume ישאל אותו שוב.
- **עצירה של משתמש שומרת את התשובות שבדרך,** כמו עצירה בגלל שגיאה (#241), ו-resume לא שואל שוב את הכותבים
  האלה. `report_progress` זורק `JobStoppedError`, שיורש מ-`RunStoppingError`, רק כשהמסד מאשר שהריצה `stopped`
  באותו ניסיון. `run_pipeline` לא מתחיל batch חדש, ושומר ומדווח את אלה שבדרך.
- **אחרי עצירה לא נשלחים כותבים חדשים, אבל כותב שכבר בדרך מסיים כרגיל,** כולל בקשה שמחכה למגבלה וניסיונות
  חוזרים (עד 4 קריאות). לכן ה-worker יכול לסיים רק אחרי 10 דקות בערך, ועד אז resume נדחה.
- **ה-heartbeat ממשיך עד שה-worker של ריצה שנעצרה מסיים,** ולכן resume לא מתחיל כותב שני לאותה תיקייה, גם אם
  ה-heartbeat האחרון לפני העצירה היה ישן וגם כשכותב מחכה ל-Ollama בלי מגבלת זמן.
- **ביטול, ניסיון חדש או heartbeat שאבד** נשארים כמו קודם: ה-batches שבדרך ננטשים ולא נשמרים.

## תוספת: כל המודלים של ספק מורשה (#261, 02/01/2027)

- **הלקוחה אישרה לשלוח פוסטים לספקים חיצוניים, גם לכאלה שעלולים לשמור אותם או לאמן עליהם.** לכן הפלטפורמה כבר לא
  מסננת חברות מאחורי OpenRouter: הרשימה הקבועה, `zdr` ו-`data_collection` הוסרו. נשאר רק `require_parameters`, כדי
  שחברה לא תתעלם מאפשרות שביקשנו. לפני כל התחלה ו-resume המשתמש רואה לאן הפוסטים נשלחים, ומי רשאי לשמור
  אותם או לאמן עליהם, ומאשר. האישור הוא בממשק בלבד; אישור בשרת עם הערכת עלות הוא #187.
- **דלוק לכולם, או דלוק למשתמש.** המודלים ב-`recommended_models` דלוקים לכולם. כל משתמש מדליק לעצמו עוד מודלים בהגדרות
  (הטבלה `added_llm_models` ב-`accounts`), בלי אישור אדמין. ה-API מקבל רק מודל שהספק מציע עכשיו ב-`LLMProvider.list_models`:
  כזה שמחזיר JSON (ככל שהספק מדווח; Groq לא מדווח), שההקשר שלו מספיק לפרומפט הארוך ביותר ולתשובה, ושלא מחפש
  באינטרנט ולא פועל בעצמו. אורך הפרומפט שייך לניתוח: כל feature ששואל מודל מצהיר עליו ב-`longest_prompt` ב-`FEATURES`.
- **"דלוק לכולם" לא אומר "נבדק".** `OfferedModel.is_tested` נכון רק למודל שהרצנו עליו שאלון. כל מודל אחר מסומן ככזה שלא
  נבדק, גם אם הוא דלוק לכולם.
- **כל משתמש יכול גם לכבות לעצמו מודל שדלוק לכולם, כולל מקומי** (02/01/2027, הטבלה `hidden_llm_models`), ולהדליק אותו שוב.
  זה משפיע רק על מה שמוצע לו בריצה חדשה. ריצה קיימת על המודל עדיין מוצגת וממשיכה.
- **OpenRouter: מה מציעים.** מהרשימה הציבורית `/api/v1/models`, שנשמרת בזיכרון שעה. בלי גרסאות `:batch` (API אחר, מושהה),
  בלי שמות `~...-latest` (המודל שמאחוריהם מתחלף) ובלי נתבים שבוחרים מודל לכל בקשה. המחיר מגיע רק משם, בבקשה
  נפרדת, כך שספק שלא עונה מסתיר את המחיר ולא עוצר את הטופס.
- **הריצה שייכת למודל שלה, לא לרשימה.** resume עובד גם אם מי שממשיך לא הדליק את המודל, או שמי שהדליק כיבה
  אותו, אבל רק דרך ספק מורשה. `params.model_label` נקבע בשרת בתחילת הריצה, כדי שהשם יוצג גם אחרי שהמודל נעלם.
  בריצות מלפני השינוי הוא חסר ולא מושווה, ולכן הן ממשיכות כרגיל.
- **`model_id` משותף רק כשידוע שזה אותו מודל** (`weights_of`, לפי המודלים שדלוקים לכולם). אחרת הוא
  `<provider>/<model>`, ולכן ריצה כזו ממשיכה רק אצל אותו ספק.
- **האפשרויות תלויות במודל.** `request_options(model)` לא שולח `temperature`, `reasoning` או `effort` שהמודל לא מקבל, אחרת
  `require_parameters` לא משאיר אף חברה. GPT-6 ו-Claude 5 לא מקבלים `temperature`, ולכן התשובות שלהם משתנות יותר
  בין ריצות. מה שנבחר בתחילת הריצה נשמר ב-`provenance.llm_options`, עם `provenance.llm` שאומר לאיזה ספק ומודל
  הוא שייך, ונשלח שוב ב-resume אצל אותו ספק גם אם הרשימה של הספק השתנתה בינתיים. ספק אחר מקבל את
  האפשרויות שלו, והן לא נשמרות (#241).
- **ריצה מלפני השינוי שומרת את הכללים שלה,** כולל רשימת החברות הקבועה: כל הבקשות שלה נשארות זהות, ומי שהתחיל אותה
  עשה זאת כשהובטח לו שהפוסטים לא יישמרו.
- **חיפוש באינטרנט כבוי בכל בקשה ל-OpenRouter,** גם ב-resume של ריצה ישנה, כי חשבון יכול להפעיל תוספים כברירת מחדל,
  פוסט הוא טקסט לא מהימן, והתוצאות צריכות להיות ברות השוואה. חשבון שחוסם שינוי של התוספים גובר על הבקשה.
- **מודל שהספק הסיר** מכשיל את הריצה בהודעה ברורה. התוצאות של ריצות קודמות נשארות פתוחות.

## תוספת: רמת החשיבה ואורך הטקסט לכל כותב (#312, 02/01/2027)

- **שתי בחירות חדשות ב-params של השאלון,** ושתיהן משפיעות על הציונים: `reasoning` (`low`, `medium`, `high`)
  ו-`text_per_author` (`standard`: 12,000 בתים ועד 80 פוסטים; `long`: 48,000 בתים ועד 320). ה-API בודק את מספר
  הפוסטים לפי אורך הטקסט. המקסימום של `min_words` נשאר 1,000, כי המינימום נועד להשאיר בחוץ כותבים עם מעט טקסט.
- **בלי ערך, הריצה מתנהגת כמו קודם:** `low` אם המודל מקבל אותו, אחרת ברירת המחדל של המודל, וטקסט `standard`. שדה בלי
  ערך לא נכתב ל-params, ולכן ריצות מלפני השינוי ממשיכות כרגיל. `low` מפורש שולח בדיוק את אותה בקשה.
- **הספק מצהיר מה אפשר לבחור,** ב-`LLMProvider.abilities(model)`: הרמות, כמה טוקנים החשיבה והתשובה יכולות לתפוס
  יחד בכל רמה, והפרומפט הארוך ביותר שנכנס לצידן. ברירת המחדל היא בלי בחירה. הקוד המשותף לא מכיר שמות של ספקים.
  - OpenRouter קורא את זה מהרשימה הציבורית שלו. אם אי אפשר לקרוא אותה, הטופס נטען ומציע רק את ברירות המחדל.
  - Groq מצהיר רק על `low`, למודלים שהוא שולח להם `low` גם היום. בלי זה, ריצה שהתחילה ב-OpenRouter עם `low` לא הייתה
    יכולה להמשיך שם. התוכנית החינמית שלו מתאימה רק לבקשות קצרות.
  - Ollama לא מצהיר על כלום.
- **מקום לתשובה:** ב-OpenRouter `medium` מקבל 8,192 טוקנים ו-`high` מקבל 16,384, לחשיבה ולתשובה יחד. רמה מוצעת רק אם
  המודל יכול לכתוב כל כך הרבה, ואם זה לכל היותר חצי מההקשר. `long` מוצע רק אם הוא נכנס ליד התשובה הארוכה ביותר
  של המודל, גם בעברית (טוקן לכל אות). `longest_prompt`, שקובע אילו מודלים אפשר להדליק, נשאר לפי `standard`.
- **זמן:** בקשה עם יותר מקום לתשובה או עם פרומפט ארוך יכולה להשתמש בכל 139 השניות של הקריאה, ולא רק ב-60. המגבלה
  לקריאה לא השתנתה, ולכן כותב אחד עדיין מסתיים בתוך עשר הדקות של החלטה 3.
- **resume שומר את הבחירות של הריצה.** הוא מציע רק ספקים שתומכים בהן, וה-handler בודק שוב. ספק ומודל שהאפשרויות שלהם
  כבר שמורות ב-`provenance` תמיד יכולים להמשיך, גם אם הרשימה השתנתה או לא נקראת. `provenance.max_posts_bytes` הוא המגבלה
  האמיתית של הריצה.
- **לא ידוע שיותר חשיבה או יותר טקסט משפרים את הציונים** (#188), וריצות עם בחירות שונות לא ברות השוואה ישירה.

## מחוץ להיקף

- **ניתוח על כל הקורפוס או בכמה שלבים,** כמו מידול נושאים (אימון אחד על כל הקורפוס). המסמך מגדיר רק שלב
  batched אחד, `POST` או `AUTHOR`, ואין עדיין מקום לשמור מודל מאומן. ה-handler החופשי ו-`run_dir` כארגומנט
  לא סוגרים את הדרך, אבל מודול כזה כנראה יצטרך ADR נוסף.
- איסוף תוצאות לכל כותב, ייצוא וגרפים.
- רשימת מודולים דינמית בממשק.
- ניסיונות חוזרים ובידוד שורות בתוך batch.

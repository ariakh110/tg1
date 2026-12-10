# معماری: ثبت سریع تماس CRM

## تصمیم‌ها

- API جدید `POST /crm/phone-intake/` با همان مجوز CRM ادمین؛ یک `transaction.atomic()` برای ثبت هماهنگ تماس، فرصت و کار.
- درخواست `request_key` از نوع UUID می‌گیرد و آن را به `CrmTask.idempotency_key` وصل می‌کند. تکرار همان کلید، کار موجود را برمی‌گرداند.
- شماره با `normalize_phone` یکسان‌سازی و با `Customer.phone` دقیق تطبیق داده می‌شود. مشتری موجود فقط لینک می‌شود؛ داده‌هایش تغییر نمی‌کند.
- سابقه در `CustomerActivity(kind=call,direction=inbound)` ثبت می‌شود. کار در `CrmTask` می‌آید؛ با موعد خالی در دستهٔ بدون موعد می‌ماند.
- انتخاب فرصت موجود فقط وقتی پذیرفته است که متعلق به همان مشتری باشد. عنوان فرصت تازه، `CrmOpportunity(source_type=manual,stage=new_inquiry)` می‌سازد و رویداد مرحله با `transition_opportunity` ثبت می‌شود.
- اگر مشتری جدید و منبع تماس ورودی باشد، signal فعلی اتوماسیون همچنان اجرا و لاگ می‌شود؛ چون ثبت سریع خودش کار مشخص را ساخته، اتوماسیون از ساخت کار عمومی تکراری پرهیز می‌کند.
- مدل‌های مالی و `StoreOrder` فقط خوانده می‌شوند؛ `source_order_id` کار از فرصت موجود سایت مشتق می‌شود.
- UI جست‌وجوی دقیق شماره را با API مشتریان debounce می‌کند، و در صورت وجود مشتری، فرصت‌های همان مشتری را برای لینک نشان می‌دهد.

## جریان داده

```mermaid
flowchart TD
    A[اپراتور: ثبت تماس در صف] --> B[جست‌وجوی شمارهٔ نرمال‌شده]
    B --> C{مشتری دقیق پیدا شد؟}
    C -->|بله| D[استفاده از مشتری موجود]
    C -->|خیر| E[نام لازم + ساخت مشتری incoming_call]
    D --> F[ثبت اتمیک فعالیت inbound]
    E --> F
    F --> G{فرصت موجود انتخاب شد؟}
    G -->|بله| H[اعتبارسنجی تعلق به مشتری]
    G -->|خیر، عنوان تازه دارد| I[ساخت فرصت دستی]
    G -->|خیر، عنوان ندارد| J[بدون فرصت]
    H --> K[ساخت CrmTask با کلید درخواست]
    I --> K
    J --> K
    K --> L[صف فروش + تایم‌لاین مشتری]
```

## ERD وضعیت موجود و اتصال پیشنهادی

```mermaid
erDiagram
    Customer ||--o{ CustomerActivity : has
    Customer ||--o{ CrmTask : has
    Customer ||--o{ CrmOpportunity : tracks
    CrmOpportunity ||--o{ CrmTask : groups
    CustomerActivity }o--o| CrmOpportunity : references
    StoreOrder ||--o| CrmOpportunity : projects
```

## API پیشنهادی

ورودی: `request_key`, `phone`, `name`, `company?`, `summary?`, `next_action`, `due_at?`, `opportunity?`, `opportunity_title?`. `opportunity` و `opportunity_title` هم‌زمان مجاز نیستند. نام فقط برای مشتری تازه لازم است.

خروجی: خلاصهٔ مشتری (شناسه/نام/شماره/تازه یا موجود)، شناسهٔ فعالیت، فرصت (در صورت وجود)، کار و وضعیت replay. هیچ endpoint پیام‌رسانی فراخوانی نمی‌شود.

## مرز تراکنش و خطا

هر اعتبارسنجی قبل از commit انجام می‌شود. خطای شماره، نام تازه، فرصت نامرتبط، یا ساخت فعالیت/فرصت/کار، کل ثبت را rollback می‌کند. تکرار `request_key` پیش از ساخت مشتری یا activity تشخیص داده می‌شود. callback موجود signal بعد از commit می‌ماند؛ خطای سیستم اتوماسیون نباید تراکنش تماس را پس بگیرد.

## تصمیم عدم مهاجرت

فیلدهای موردنیاز (`Customer`, `CustomerActivity`, `CrmTask`, `CrmOpportunity`) حاضرند؛ این برش migration ندارد. این معماری وضعیت جدید را «پیشنهاد» می‌کند و دیاگرام‌های ERD از مدل‌های واقعی پروژه استفاده می‌کنند.

---
name: KavehMetal CRM Mobile Call Capture
type: architecture-spine
purpose: build-substrate
altitude: feature
paradigm: Hexagonal architecture with server-owned authorization and event persistence
scope: Flutter companion app, native call capture, CRM API, role/assignment settings
status: final
created: 2026-11-10
updated: 2026-11-10
binds: [FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, FR-9, FR-10]
sources:
  - ../prds/prd-KavehMetal-CRM-Mobile-Calls-2026-11-10/prd.md
companions: []
---

# Architecture Spine — KavehMetal CRM Mobile Call Capture

## Design Paradigm

Hexagonal architecture. Flutter application services depend on ports for CRM networking and an encrypted local queue. Both platforms use the same manual call-result form; no cellular call-event or call-history adapter is included. The Django API is the sole owner of role policy, row scope, assignment, idempotency and CRM writes.

## Invariants & Rules

### AD-1 — Cellular call reporting is manual on both platforms `[ADOPTED]`

- **Binds:** FR-5, FR-10
- **Prevents:** collecting call data without the user's knowledge, replacing the phone app against the owner's preference, or claiming automatic cellular call detection.
- **Rule:** Android and iOS use the same user-opened manual call form. The app does not request `ROLE_DIALER`, `InCallService`, Call Log permissions, read call history, or create post-call notifications. The user may initiate a phone call from an assigned customer's `tel:` action if implemented, but the app receives no call metadata from that action.

### AD-2 — One explicit choice gates each upload `[ADOPTED]`

- **Binds:** FR-4, FR-5, FR-6, FR-9
- **Prevents:** default-button focus, opening the form, policy mode, or a retry silently becoming consent.
- **Rule:** The role policy is `ASK` or `OFF`, with a UI-only default action `REGISTER`/`DISCARD`; there is no automatic-record mode. `ASK` shows a confirmation after the user completes the manual result form. Only a deliberate `ثبت` in that confirmation uploads the completed result. `DISCARD`, cancel, and a form first submitted while `OFF` never upload. A previously consented offline record remains eligible after the policy changes to `OFF` only if its immutable server policy revision was `ASK` at consent time and the CRM role is still active.

### AD-3 — The backend is the authorization authority `[ADOPTED]`

- **Binds:** FR-1, FR-2, FR-3, FR-4, FR-7, FR-8
- **Prevents:** Flutter or hidden navigation fields granting CRM access or user assignment.
- **Rule:** Reuse existing JWT authentication. Derive effective CRM scope server-side in priority order `ADMIN/staff > MARKETER > CRM_SALES > none`; ignore `BUYER`/`SELLER` when resolving CRM scope. `ADMIN/staff` and `MARKETER` retain current broad CRM scope; `CRM_SALES` receives assigned-row scope only. Role/policy changes never bypass API permission checks.

### AD-4 — Customer assignment is the row-scope root `[ADOPTED]`

- **Binds:** FR-2, FR-3, FR-7, FR-8
- **Prevents:** one endpoint or aggregate revealing an unassigned or another salesperson's customer.
- **Rule:** Add nullable `Customer.assigned_to`. Existing rows remain unassigned until a manager explicitly assigns them; do not backfill to an arbitrary account. `CRM_SALES` has an explicit API allowlist for assigned customers, their activities, owned tasks/follow-ups/opportunities, read-only balance and transaction history scoped to those customers, its own call captures and work queue. Restrict list, search, detail, nested data, financial querysets, aggregates, funnel and every object action to assigned customer IDs. Tasks/opportunities must be owned by the current user and linked only to a customer assigned to that user. Deny all financial create/update/delete/refund/payment actions and deny messaging, assistant, campaign, automation and full-admin routes. Use the same scope for web CRM and mobile API.

### AD-5 — Mobile call capture is one idempotent server transaction

- **Binds:** FR-6, FR-7, FR-8, FR-9
- **Prevents:** a retry creating duplicate customers, activities or next actions; a restricted-phone lookup leaking a customer.
- **Rule:** `CrmMobileCallCapture.event_uuid` is globally unique and is the idempotency key for the entire request. A replay returns the prior capture only to its actor; another actor gets the neutral not-found response. In a database transaction, store explicit consent and metadata, match only an in-scope customer, create a new customer assigned to the actor only when a valid Iranian mobile is globally new, and create `CustomerActivity` plus optional owned `CrmTask`. A withheld/invalid or existing unassigned/out-of-scope number becomes a `PENDING_REVIEW` capture without a customer link; its response does not disclose whether a customer matched. Admin/Marketer review may assign/link it and create projections once. On rejection, redact phone, summary and call metadata while retaining a minimal audit tombstone.

### AD-6 — Role policy is versioned and server-owned

- **Binds:** FR-1, FR-4, FR-5, FR-6
- **Prevents:** stale mobile configuration or client-side role editing changing call behavior without an audit.
- **Rule:** Persist one current `CrmMobileCallPolicy` and append-only revision history per CRM role. `ADMIN` policy changes require an authorized full-admin account. `BUYER` and marketplace `SELLER` cannot enable mobile CRM capture. Mobile refreshes effective role/policy on login and before presenting the confirmation when online; each event carries role code, immutable revision, user-entered call time and consent time, while the server records receipt time and actor. Accept only when that revision was `ASK` at the consent time; a backdated call time cannot bypass a later `OFF`. An earlier consented offline event may sync after a later `OFF` revision, but a form first submitted during `OFF` is rejected. For accounts with several CRM roles, use the same effective-scope priority as AD-3.

### AD-7 — Offline call data is encrypted and account-bound

- **Binds:** FR-5, FR-6, FR-9
- **Prevents:** readable phone/summary data or one user's queued calls being sent under another user's session.
- **Rule:** Store unsubmitted drafts or consented offline call records locally only as authenticated ciphertext; protect the encryption key with Android Keystore/iOS Keychain. Namespace each queue by site user ID. Explicit `DISCARD` deletes immediately; an unsubmitted draft expires locally after seven days. A consented retry stays encrypted until acknowledged, discarded explicitly or expired by CRM retention. Never log phone numbers or summaries in app/server diagnostics. If auth/policy refresh fails, hold queued items and do not send them with a different account.

### AD-8 — Existing CRM entities remain the projection surface

- **Binds:** FR-3, FR-6, FR-7, FR-8
- **Prevents:** a parallel mobile-only CRM that is invisible to the current work queue or leaks changes into transactional orders.
- **Rule:** A linked call appears as `CustomerActivity(kind=call)` with call-capture metadata and actor. Follow-up work uses existing `CrmTask`/`CrmFollowUp`; opportunities use existing `CrmOpportunity`. A pending-review capture is a separate resolution queue and is not shown as a linked customer activity until manager resolution. Do not create or mutate orders, payments, transaction amounts or outbound messages.

### AD-9 — Flutter owns the manual call-result flow on both platforms

- **Binds:** FR-5, FR-6, FR-10
- **Prevents:** platform-specific call permissions and divergent Android/iOS consent flows.
- **Rule:** Flutter owns login, customer matching, manually entered call details, explicit confirmation, task form and sync on both platforms. No Android native call service, call-state bridge, phone role or post-call notification is included. Platform-specific code is limited to standard secure storage and supported system integration such as opening a user-selected phone number.

### AD-10 — Existing deployment boundaries stay independent

- **Binds:** FR-1, FR-3, FR-4, FR-10
- **Prevents:** bundling server secrets in an APK/IPA or conflating mobile releases with the website deploy.
- **Rule:** Put the independent Flutter project in the standalone sibling directory `C:\Users\aria\Documents\DEV\platform\kavehmetal mobile`, outside both the backend and frontend repositories. The Next.js app does not import its runtime. Backend migrations/API deploy through the existing backend process; admin assignment/policy UI through the existing frontend process; Android package signs with a local/release-keystore outside Git; iOS archive requires macOS/Xcode signing. Use HTTPS and environment-specific API origin; no secrets ship in the mobile bundle.

## Dependency Direction

```mermaid
flowchart LR
  subgraph Mobile[Flutter companion]
    UI[Flutter UI] --> App[Application services]
    App --> Ports[Repository and manual call form ports]
    Ports --> APIAdapter[REST/JWT adapter]
    Ports --> QueueAdapter[Encrypted queue adapter]
    Android[Android Flutter manual form] --> App
    IOS[iOS Flutter manual form] --> App
  end
  APIAdapter --> API[Django REST API]
  QueueAdapter --> OSKey[Android Keystore / iOS Keychain]
  API --> Policy[Role policy and access scope]
  Policy --> CRM[CRM service transaction]
  CRM --> DB[(Django database)]
  Web[Next.js admin CRM] --> API
```

## Consistency Conventions

| Concern | Convention |
| --- | --- |
| Role codes | Stable ASCII `ADMIN`, `MARKETER`, `CRM_SALES`, `BUYER`, `SELLER`; Persian labels in UIs. |
| Customer assignment | `Customer.assigned_to` is the canonical CRM row scope; null means unassigned and hidden from CRM_SALES. |
| Event identity | Client UUID per call, server unique constraint, reused unchanged on retry. |
| Time | Transmit ISO-8601 UTC instants; render local time in the device/site timezone. |
| API errors | Restricted customer and nonexistent phone use a neutral response; detail/retrieve does not distinguish forbidden vs missing. |
| Consent | Server stores event UUID, actor, effective role, policy version, user-entered call time, client consent time and server receipt time. |
| Activity | Existing `CustomerActivity` remains the timeline; no parallel order/payment write path. |
| Diagnostics | Record event UUID/status only; redact numbers, notes, tokens and encrypted payloads. |
| UI | Persian RTL, accessible labels/focus and responsive Flutter layouts; no call-related lock-screen notifications. |

## Stack

| Name | Version / boundary |
| --- | --- |
| Flutter | 3.47.2 stable baseline at design time; verify SDK/lockfile when SDK is installed. |
| Dart | 3.13 baseline from the Flutter 3.47 release line. |
| Cellular calls | Manual CRM call form on Android and iOS; no Telecom integration, Phone role or Call Log permission. |
| Backend | Existing Django + DRF + SimpleJWT project; no replacement auth stack. |
| Web admin | Existing Next.js App Router/React project; admin policy/assignment screens stay here. |
| Packages | Exact Flutter plugin versions, Android Gradle/Kotlin template and iOS deployment target are pinned only after SDK/toolchain setup; keep them minimal and lock the resolved graph. |

## Structural Seed

### Core records

```mermaid
erDiagram
  User ||--o{ UserRole : has
  User o|--o{ CrmMobileCallPolicy : configures
  CrmMobileCallPolicy ||--|{ CrmMobileCallPolicyRevision : versions
  CrmMobileCallPolicyRevision ||--o{ CrmMobileCallCapture : authorizes
  User o|--o{ Customer : assigned_to
  User ||--o{ CrmMobileCallCapture : records
  Customer ||--o{ CustomerActivity : timeline
  Customer o|--o{ CrmTask : work
  Customer o|--o{ CrmOpportunity : sales
  User o|--o{ CrmTask : owns
  User o|--o{ CrmOpportunity : owns
  Customer o|--o{ CrmMobileCallCapture : resolves_to
  CrmMobileCallCapture o|--o| CustomerActivity : projects_as
  CrmMobileCallCapture o|--o| CrmTask : creates
```

`CrmMobileCallPolicy` is unique per role (role code, current mode/default action/version, updated actor/time); append-only revisions preserve each version's mode/default. `CrmMobileCallCapture` stores a unique event UUID, actor, effective role/policy version, `source=MANUAL`, client consent time, server receipt time, raw phone entered by the user when present, optional normalized Iranian mobile, direction, user-entered occurred time, optional duration/status, result, optional next action/due time, resolution state and optional links to Customer/Activity/Task. `Customer.assigned_to` is nullable; `CustomerActivity` gains the nullable relation/serialization needed to expose manually entered call metadata. Existing rows are not assigned by migration. CRM_SALES serializers may expose only read-only balance and transaction history whose customer is in the actor's assigned queryset; transaction write APIs remain denied.

### Call-to-CRM flow

```mermaid
sequenceDiagram
  actor Seller as کارشناس فروش
  participant App as Flutter CRM form
  participant Local as Encrypted local queue
  participant API as Django CRM API
  participant DB as CRM database
  participant Manager as مدیر/بازاریاب
  Seller->>App: Open manual call form
  Seller->>App: Enter number, direction, time and summary
  App-->>Seller: Confirm: save this result to CRM?
  Seller->>App: Explicit register choice
  App->>Local: Persist encrypted event UUID + policy version
  App->>API: POST after explicit confirmation, JWT + consent metadata
  API->>DB: Check role/scope + event UUID
  alt New number or assigned customer
    API->>DB: Transaction: capture + customer link + activity + optional task
  else Existing but unassigned/other owner
    API->>DB: Transaction: pending-review capture, no customer link
    DB-->>Manager: Restricted review queue
  end
  API-->>App: Linked or pending status; replay-safe response
  App->>Local: Delete acknowledged ciphertext
```

### Deployment and runtime

- **Mobile dev/release:** Flutter Android build on Windows or CI; test the manual form on Android devices. iOS build/signing on macOS with Xcode and Apple credentials. Release signing material stays outside Git.
- **Backend:** existing Django deployment, additive migration, existing HTTPS domain. No mobile-specific credentials or third-party telephony provider.
- **Web admin:** existing Next.js deployment; adds role policy and customer assignment controls, while API remains the authorization boundary.
- **Offline:** calls are not detected or synced from call history; only user-entered and explicitly consented data becomes queued. There are no post-call local notifications or push-provider dependency.
- **Operating limits:** Android and iOS call registration are manual. The app cannot remind the user that an unreported phone call occurred. App-store/Play review and signing are release gates, not architecture guarantees.

## Capability → Architecture Map

| Capability | Lives in | Governed by |
| --- | --- | --- |
| FR-1 role split | Backend accounts model/API; frontend UsersPanel; Flutter auth guard | AD-3, AD-6 |
| FR-2 assigned-only CRM | Backend CRM querysets/permissions/serializers; web CRM | AD-3, AD-4 |
| FR-3 assignment | Backend Customer/task services; frontend CRM assignment controls | AD-4, AD-8 |
| FR-4 policy settings | Backend policy API; frontend admin panel; Flutter policy adapter | AD-2, AD-6 |
| FR-5 manual call entry | Shared Flutter form on Android and iOS; no call-event adapters | AD-1, AD-9 |
| FR-6 consented result | Flutter form; backend call-capture transaction | AD-2, AD-5 |
| FR-7 restricted number resolution | Backend pending review capture; admin CRM queue | AD-4, AD-5, AD-8 |
| FR-8 CRM follow-up | Existing CrmTask/CrmFollowUp/Opportunity | AD-5, AD-8 |
| FR-9 offline retry | Flutter encrypted account queue; idempotent API | AD-5, AD-7 |
| FR-10 RTL app/admin settings | Flutter and existing Next.js admin | AD-9, AD-10 |

## Deferred

- Android minimum SDK, Android Gradle Plugin/Kotlin versions, iOS minimum OS and exact Flutter package versions: pin from the installed stable SDK/template during the implementation plan.
- Distribution route (private APK/TestFlight vs public Play/App Store) and release signing accounts.
- Contact-name enrichment, contact-book permissions, international/landline normalization, and call recording are excluded from this MVP.

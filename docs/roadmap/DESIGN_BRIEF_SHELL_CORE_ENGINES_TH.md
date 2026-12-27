# บรีฟ: โครงโปรแกรม MTAC — UI เป็นแค่เปลือก, Core + Sub-engines, ติดตั้งง่าย, config ศูนย์กลาง, รองรับหลาย UI, ทดสอบอัตโนมัติครบ  (ยังไม่เขียนโค้ด)

> **ฉบับแก้ไขที่ 2 (2026-12-28) — อ่านส่วนนี้ก่อน**
> - Fable 5.2 ตรวจฉบับแรกแล้ว พบ MAJOR 9 ข้อ ทุกข้อตรวจกับโค้ดแล้วว่าจริง ผลการตรวจบันทึกไว้ใน `DESIGN_BRIEF_REVIEW_FABLE52.md`
> - **บรีฟนี้เป็นเอกสารทิศทาง ไม่ใช่การเปลี่ยนขอบเขตเฟส (TD-002)** ทุกหัวข้ออยู่ในเฟสที่อนุมัติไว้แล้ว ได้แก่
>   - **P06:** ทะเบียน engine + `EngineHost` + engine Engineering (PR 1 แบบใช้ provider ปลอม) โดยมี scheduler, DAG, lease และ replay ตาม `P06_PLAN.md` เป็นฐาน
>   - **P10:** `mtac serve` + named pipe + client (PR 3) และหน้า Settings จาก `config.*` (PR 4)
>   - **P07:** กฎสิทธิ์ของ `config.*`
>   - **P12:** test ติดตั้งและ launcher (PR 5 ส่วนติดตั้ง และ PR 6)
>   - **รอ owner:** engine ข้อเสนอที่ใช้ AI (PR 2) ต้องรอ A-2, A-4, A-8, S-2 และ R-2 ก่อน และต้องให้ owner ตัดสินว่า engine ใดใช้ Claude ได้ ข้อความใน PR 2 ที่ว่า "ใช้ Claude ได้เมื่อปิด A-3 และ A-7" ไม่ถูกต้อง
> - **UI สำหรับ v1.0 มีแค่ CLI และ Qt (TD-001)** Web UI ต้องมี ADR ใหม่
> - **ข้อเท็จจริงที่แก้จากฉบับแรก**
>   - **เกี่ยวกับ spec:** `envelope.schema.json` เป็นร่าง MT-CP 1.1 ส่วนโค้ดรองรับ 1.0 เท่านั้น (C-7 ยังเปิดอยู่) ใน `topic-registry.json` มีแค่ 4 topic ที่ตรงกับโค้ด ดังนั้น UI ภาษาอื่นยังต่อตาม spec ไม่ได้ ต้องมีงานเผยแพร่ schema 1.0 และ registry ฉบับเต็มก่อน (P10)
>   - **ค่าเพดานความปลอดภัย:** คือทุก `Field` ใน `platform/config.py` ที่มี `ceiling` บวกฟิลด์ที่ min = max ส่วน provider pin ไม่ใช่ค่า config แต่อยู่ในโค้ดของ adapter
>   - **โหมด in-process เมื่อมี worker:** ใช้ไม่ได้ขณะ worker ถือ store อยู่ เพราะจะได้ `store_locked`
>   - **การทดสอบชุด zip:** zip ไม่มีโฟลเดอร์ `tests` และ CLI ไม่มีคำสั่ง `doctor` test การติดตั้งจึงต้องออกแบบใหม่ใน P12 โดยผูกกับรหัส PKG-02 (บางส่วน) และ PKG-04
>   - **ข้อกำหนดของการติดตั้ง:** "ไม่ต้องใช้ admin และไม่ต้องต่อเน็ต" ใช้ได้กับขั้นแตก zip เท่านั้น Git, Codex หรือ Claude CLI, การ login และ ACE ของ C-1 ยังเป็นสิ่งที่ต้องมีต่อเครื่อง
>   - **การย้ายโฟลเดอร์:** อาจต้องรัน `install.bat --recreate`
>   - **ไฟล์ zip ใน `dist/`:** เป็นของเก่าจาก P02
> - **รหัส test:** ใช้รหัสที่มีอยู่แล้วใน RTM (COM-002/012/020, PKG-02/04) แทนการตั้งรหัสใหม่ที่ซ้ำความหมาย
> - เนื้อหาด้านล่างคงไว้เป็นประวัติ ถ้าขัดกับส่วนนี้ ให้ถือส่วนนี้


- **ที่มา:** owner สั่ง (2026-12-28): "ออกแบบโปรแกรมโดยใช้แนวคิด UI just shell, Engine section (Core and Sub engines) ต้องนำไปติดตั้งที่เครื่องอื่นๆได้ง่าย (ไม่ต้องใช้ pyinstaller ไม่ต้องทำเป็น EXE) centric configs, SSOT, easy to integrate with many UI type, support full automate test"
- **สถานะ:** ข้อเสนอ (PROPOSED) ยังไม่ใช่ SSOT ถ้า owner อนุมัติ จะใช้เป็นแนวทางของแผน P06 และเฟสถัดไป
- **หลักฐานสภาพปัจจุบัน:** [AS_BUILT_ARCHITECTURE.md](../architecture/AS_BUILT_ARCHITECTURE.md) (ผ่านการตรวจโดย Fable 5.2 แล้ว)
- **ขอบเขต:** บรีฟนี้ไม่เปลี่ยนการตัดสินใจที่อนุมัติแล้ว ทุกข้อด้านล่างอยู่ภายใต้ blueprint §3–§4, ADR-002/014/019/020, AES-001/003/005/007 และ MAC-APP-011 ข้อไหนเป็นของใหม่จะเขียนกำกับว่า **ใหม่**

## ข้อกำหนดของ owner เทียบกับสิ่งที่มีอยู่แล้ว

| ข้อกำหนด | ที่ตัดสิน/อนุมัติไว้แล้ว | มีในโค้ดแล้ว | ยังขาด |
|---|---|---|---|
| UI เป็นแค่เปลือก | AES-001; `specs/v060/engine-boundaries.json`: shell ห้ามแตะ database, git, provider, engine, process runner และ gate authority | `shells/cli.py` import เฉพาะ `ports` และ test ด้านสถาปัตยกรรมบังคับกฎ import | UI เรียกงาน AI ไม่ได้ เพราะ CLI เข้าถึงได้แค่ core |
| Engine section (Core + Sub-engines) | blueprint §4.1 (engine 10 ตัว), MT-CP §7 (`EngineHost`) | `EnginePort` และ `EngineHost` มีแล้ว และด่านตรวจรับข้อเสนอ (admission) ของงานออกแบบ วางแผน และเกณฑ์ตรวจรับ มีแล้ว | ยังไม่มี engine จริงสักตัว `EngineHost` ยังไม่ได้เชื่อม ยังไม่มี scheduler |
| ติดตั้งง่าย ไม่ใช้ PyInstaller ไม่ทำ EXE | **MAC-APP-011:** zip ที่มี source + CPython 3.13.5 ในตัว + `install.bat` ติดตั้งแบบออฟไลน์ | `package.bat` สร้าง zip จาก allowlist พร้อม SHA256SUMS; `install.bat` ติดตั้งด้วย runtime ในตัว; `dist/MTAC-0.2.0.dev0-win64.zip` | ยังไม่มี launcher ให้ผู้ใช้ ยังไม่ได้ทดสอบ install/upgrade/uninstall บนเครื่องสะอาด (G12) |
| config ศูนย์กลาง | AES-003 (blueprint §4.3): Settings Center เดียว รวมชั้น default → ผู้ใช้ → โปรเจกต์ → การรัน และค่าเพดานความปลอดภัยชนะทุกชั้น | `platform/config.py`: ไฟล์ `settings.toml` ไฟล์เดียวใน `PathManager.config_dir()`; มีเฉพาะ `child_environment` ใน `platform/paths.py` ที่อ่าน `os.environ` ได้ | UI แก้ config ผ่าน core ไม่ได้ (ยังไม่มี topic `config.*`) และยังไม่มี schema ให้ UI ใช้สร้างหน้าตั้งค่า |
| SSOT | constitution: ข้อเท็จจริงแต่ละอย่างอยู่ที่เดียว | registry ของ topic, `specs/v060/*.json` และ test ที่ตรวจว่า spec กับโค้ดตรงกัน | ยังไม่มีทะเบียน engine (ตอนนี้ยังไม่มี engine) |
| รองรับ UI หลายแบบ | ADR-019 (MT-CP: JSON แบบมีกรอบ), ADR-020 (named pipe ที่ล็อก DACL), ADR-014 (ปิด UI แล้วงานไม่หยุด) | codec ของ MT-CP มีแล้ว (`communication/codec.py`) แต่ยังไม่มี transport | ยังไม่มี process แยกของ core และยังไม่มี client ระยะไกล |
| ทดสอบอัตโนมัติครบ | AES-005 (blueprint §4.6): ชุด QUICK / FULL / UI / SECURITY / LIVE / ENDURANCE / RELEASE | `test.bat` (QUICK) และ `test-full.bat` (FULL พร้อมไฟล์หลักฐาน); FULL ล่าสุด: product 1043 run / 1042 pass / 1 skip; มี architecture test, mutation check และ provider ปลอม | ยังไม่มี test ร่วมที่ใช้กับ UI ทุกแบบ ยังไม่มี test ติดตั้งอัตโนมัติ ยังไม่มี CI (P09) และยังไม่มี UI test (P10) |

## ปัญหาตอนนี้
- **UI สั่งงาน AI ไม่ได้:** `__main__.py` → `bootstrap.open_cli_session` (`bootstrap.py:95-98`) สร้างแค่ `build_platform` + `build_core` ส่วน gateway, provider, verifier และ attempt ถูกสร้างเฉพาะใน `tools/p03_slice.py:234, 343` จึงยังไม่มี UI แบบไหนสั่งงาน AI ได้
- **ไม่มี engine ที่เสียบได้จริง:** ไม่มี class ไหนใน `src/mtac` ที่ implement `EnginePort` และ `core/engine_host.py` ถูกใช้แค่ใน `tests/unit/test_core.py`
- **UI ตัวที่สองต้องอยู่ใน process เดียวกับ core:** ตอนนี้ core กับ shell รันใน process เดียว ถ้าจะมี UI ตัวที่สอง (Qt) หรือให้ปิด UI แล้วงานยังเดินต่อ (ADR-014) ต้องมี process แยกของ core และช่องทางสื่อสาร
- **UI แก้ config ได้ทางเดียวคือแก้ไฟล์เอง:** การแก้ไฟล์ตรงจะข้ามการตรวจ revision และ CAS ของ ConfigManager
- **การติดตั้งทำงานแล้ว แต่ยังขาด:** (ก) ไฟล์เปิดโปรแกรมสำหรับผู้ใช้ (ตอนนี้มีแค่ `run-cli.bat` สำหรับ dev) (ข) test อัตโนมัติแบบ "แตก zip → install → smoke" (ค) วิธีอัปเกรดและถอนการติดตั้งที่เขียนไว้ชัด

## ข้อเสนอ: ภาพรวม

```mermaid
flowchart TB
  subgraph UIs["UI = เปลือก (เปลี่ยน/เพิ่มได้ โดยไม่แตะ core)"]
    CLI["CLI (มีแล้ว)"]
    QT["PySide6 Desktop (P10)"]
    OTHER["UI อื่น ๆ (ภายหลัง)<br/>พูด MT-CP ผ่าน named pipe"]
  end
  CLIENT["mtac.client<br/>RemoteApplicationPort (ใหม่)<br/>= ApplicationPort เดียวกัน"]
  subgraph WORKER["Core worker process: `mtac serve` (ใหม่) — ทำงานต่อแม้ปิด UI"]
    PIPE["MT-CP server<br/>named pipe + DACL + HMAC (ADR-020)"]
    FACADE["CoreFacade = ApplicationPort<br/>(ประตูเดียว)"]
    ORCH["Orchestrator / Scheduler / DAG (P06)"]
    GOV["Governor · IntegrityGuard · Store"]
    HOST["EngineHost + Engine registry (ใหม่)"]
    GW["AI Gateway → Codex / Claude"]
  end
  subgraph ENG["Sub-engines (แต่ละตัว = EnginePort: describe + execute)"]
    E1["Engineering<br/>(ห่อ AttemptRunner)"]
    E2["Planning"]
    E3["Architecture"]
    E4["Acceptance design"]
    E5["Research / Knowledge"]
    E6["Verification"]
  end
  CFG[("settings.toml ไฟล์เดียว<br/>ConfigManager")]

  CLI -->|"in-process (ทดสอบ/dev)"| FACADE
  CLI --> CLIENT
  QT --> CLIENT
  OTHER --> PIPE
  CLIENT --> PIPE --> FACADE
  FACADE --> ORCH --> HOST --> ENG
  ENG -->|"ข้อเสนอเท่านั้น"| HOST
  HOST -->|"admission โดย core"| GOV
  ENG -.->|"ผ่าน port ที่ core ให้"| GW
  FACADE --> CFG
```

**หลักที่บังคับด้วย test:**
1. **ประตูเดียว:** UI ทุกแบบคุยกับ core ผ่าน `ApplicationPort` เท่านั้น (`dispatch`, `query`, `events`) จะเรียกใน process เดียวกันหรือผ่าน pipe ก็ใช้ interface เดียวกัน
2. **engine เสนอ core ตัดสิน:** engine รับ `EngineRequest` + `ExecutionContext` ที่มีเฉพาะ port ที่ core อนุญาต แล้วคืน `EngineResult` ที่เป็นข้อเสนอเท่านั้น core ตรวจรับผ่าน admission (มีแล้วสามตัว) และมีแต่ Governor ที่ออกผลเกตได้
3. **SSOT ของรายการ:** engine, topic, provider pin และค่า config แต่ละอย่างมีเจ้าของโมดูลเดียว ส่วนอื่น import ไปใช้ และมี test ตรวจว่า spec ใน `specs/v060/` ตรงกับโค้ด
4. **ติดตั้ง = แตก zip:** ไม่มี EXE ไม่มี PyInstaller ไม่ต้องใช้สิทธิ์ admin และไม่ต้องต่อเน็ต (MAC-APP-011)

## ข้อเสนอ: แบ่ง 6 PR

แต่ละ PR ทำได้และ revert ได้อิสระ ลำดับตามความขึ้นต่อกัน PR 1–4 อยู่ในขอบเขต P06 ที่อนุมัติแล้ว (scheduler, DAG, roles, outbox) ส่วน PR 5–6 อยู่ใน P07/P10/P12 ตามเดิม

- **PR 1: ทะเบียน engine + เชื่อม `EngineHost` (P06)**
  - ใหม่: `src/mtac/engines/` แบ่ง engine ละโฟลเดอร์ ตามชั้นภายในที่ spec กำหนด (`ingress`, `use_case`, `domain`, `outbound_ports`)
  - ใหม่: `src/mtac/engines/registry.py` เป็นรายการ factory เดียว (SSOT) โดยมี `bootstrap.py` เป็นที่เดียวที่อ่านรายการนี้ และ `EngineHost` คุม lifecycle
  - engine ตัวแรก **Engineering** ห่อ `AttemptRunner` ที่มีอยู่ไว้ใต้ `EnginePort`
  - ผลที่ได้: CLI สั่ง attempt ผ่าน facade ได้ (topic ใหม่ เช่น `run.attempt`) แทน `tools/p03_slice.py`
  - test: architecture test ใหม่ว่า engine ห้าม import engine อื่น, Qt, credential หรือ gate authority (ตาม `engine_forbidden`)

- **PR 2: engine ข้อเสนอ: Planning, Architecture, Acceptance (P06)**
  - engine ทั้งสามเรียก AI ผ่าน gateway port ที่ core ให้ แล้วส่งผลผ่าน admission ที่มีอยู่ (`core/planning.py`, `architecture.py`, `acceptance.py`)
  - Claude โหมด PROPOSAL ใช้ได้เฉพาะ engine เหล่านี้ (ไม่มี tool) และต้องปิด A-3 กับ A-7 ก่อน

- **PR 3: Core worker process + MT-CP บน named pipe (P06, ADR-014/019/020)**
  - ใหม่: `mtac serve` รัน core เป็น process ยาว พร้อม pipe server ที่ล็อก DACL ระบุตัวตนจาก OS และใช้ HMAC session
  - ใหม่: `src/mtac/client/` มี `RemoteApplicationPort` ที่ implement `ApplicationPort` ตัวเดียวกัน CLI ใช้ได้ทั้งโหมดใน process และโหมด remote
  - เหตุผล: scheduler ของ P06 ต้องรันได้นานโดยไม่ผูกกับหน้าต่าง UI
  - UI ภาษาอื่น (เช่น C#, Node) ต่อได้ด้วยการพูด MT-CP ตาม `specs/v060/envelope.schema.json` และ `topic-registry.json` โดยไม่ต้อง import Python ของ MTAC

- **PR 4: config ผ่าน core + schema ให้ UI (P06, ใหม่)**
  - ใหม่: topic `config.get`, `config.describe` (ส่ง schema, ค่าปัจจุบัน และที่มาของแต่ละค่า) และ `config.set` (ตรวจ `expected_revision` แล้วเขียนแบบ atomic ผ่าน ConfigManager)
  - ค่าเพดานความปลอดภัยแก้ผ่าน UI ไม่ได้ เช่น `auto_paid_fallback`, `auto_merge`, `production_deploy`, provider pin
  - UI ทุกแบบสร้างหน้า Settings จาก `config.describe` ได้เอง ไม่ต้อง hard-code ฟิลด์

- **PR 5: ชุด test สำหรับ UI ทุกแบบ + test ติดตั้งอัตโนมัติ (P06 เริ่ม, P07/P12 ขยาย)**
  - ใหม่: `tests/conformance/` มี scenario ชุดเดียวที่รันได้ทั้งผ่าน `CoreFacade` ใน process และผ่าน `RemoteApplicationPort` ผลต้องเท่ากันทุก byte ของ payload (headless parity, AES-001) ใช้ provider ปลอม จึงไม่เสียโควตา
  - ใหม่: `test-install.bat` รัน `package.bat` → แตก zip ลงโฟลเดอร์ชั่วคราวที่ path มีภาษาไทยและเว้นวรรค → `install.bat` → `mtac version` / `doctor` / QUICK → ตรวจว่าไม่เขียนนอกโฟลเดอร์ที่อนุญาต (PKG-01, BAT-01)
  - เพิ่มเข้า FULL ให้ `test-full.bat` รันครบชุดเดียว

- **PR 6: launcher ให้ผู้ใช้ + คู่มือติดตั้ง/อัปเกรด/ถอน (P10/P12)**
  - ใหม่: `mtac.bat` (CLI) และ `mtac-gui.bat` (Qt, P10) ในโฟลเดอร์ที่แตก zip ใช้ `%~dp0` จึงย้ายโฟลเดอร์ได้
  - **อัปเกรด:** แตก zip เวอร์ชันใหม่ไว้ข้างกัน แล้วรัน `install.bat` ข้อมูลผู้ใช้อยู่ที่ `%USERPROFILE%\.mtac` (`paths.py:60`) จึงไม่หาย
  - **ถอน:** ลบโฟลเดอร์ โดยข้อมูลผู้ใช้ยังอยู่ จนกว่าผู้ใช้จะสั่งลบเอง
  - คู่มือภาษาไทยบอกว่าต้อง zip อะไร และส่งอะไรให้ผู้ใช้ (ตามคำสั่ง MAC-APP-011)

## สิ่งที่ไม่เปลี่ยน
- **การตัดสินใจที่อนุมัติแล้ว:** ไม่เปลี่ยน (MAC-APP-011, ADR-013 ส่วน PySide6, ADR-020, ADR-028, A-1..A-9, C-1..C-7, S-1..S-5, R-1..R-6)
- **ApplicationPort** (`dispatch`, `query`, `events`) และรูปแบบ Command/Result/Event: ไม่เปลี่ยน มีแต่ topic ใหม่ที่เพิ่มเข้าไป
- **topic เดิมทั้งหมด:** ชื่อ, payload, สิทธิ์ และ durability ไม่เปลี่ยน
- **ฐานข้อมูล SQLite:** ตารางเดิมไม่เปลี่ยน ตารางใหม่ของ scheduler อยู่ในแผน P06 และต้องมี migration
- **ตำแหน่งข้อมูลผู้ใช้** `%USERPROFILE%\.mtac` และไฟล์ `settings.toml` ไฟล์เดียว: ไม่เปลี่ยน
- **วิธีติดตั้ง** (zip + runtime ในตัว + `install.bat`): ไม่เปลี่ยน มีแต่ส่วนที่เพิ่ม
- **คำสั่ง CLI เดิม:** ไม่เปลี่ยน
- **provider:** ไม่มี fallback อัตโนมัติ ไม่มีบริการเสียเงิน รันจริงต้องได้รับอนุมัติเป็นรอบ ๆ เหมือนเดิม

## พฤติกรรมที่เปลี่ยน (ต้องได้ OK จาก owner)
1. CLI สั่ง attempt ผ่าน core ได้ ไม่ต้องใช้สคริปต์ `tools/p03_slice.py` อีก (PR 1) การรันจริงยังต้องได้อนุมัติเป็นรอบเหมือนเดิม
2. มี process แยก `mtac serve` ที่รันค้างได้ และปิด UI แล้วงานยังเดินต่อ (PR 3) ปุ่มหยุดฉุกเฉินมาใน P08 ระหว่างนี้ต้องหยุดด้วยคำสั่งเท่านั้น
3. แก้ config ได้จาก UI ผ่าน core ยกเว้นค่าเพดานความปลอดภัย (PR 4)
4. ผู้ใช้เปิดโปรแกรมด้วย `mtac.bat` หรือ `mtac-gui.bat` (PR 6)

## เทสต์
- **ต้องผ่านเหมือนเดิมโดยไม่แก้:** FULL ทั้งชุด (product 1043 / lab 102 / specs 24), architecture test, spec validator และ mutation check ทั้งสองตัว
- **ใหม่:**
  - `ARCH-ENG-01`: engine ห้าม import engine อื่น, Qt, credential หรือ gate authority
  - `ENG-REG-01`: รายการ engine ใน registry ตรงกับ `engine-boundaries.json`
  - `ENG-ADM-01`: ข้อเสนอของ engine ทุกตัวผ่าน admission เท่านั้น
  - `COM-PIPE-01..05`: DACL, ปฏิเสธ peer แปลกหน้า, HMAC, เฟรมเกิน 1 MiB, ตัดการเชื่อมต่อกลางคัน
  - `PARITY-01`: ผลแบบ in-process เท่ากับผลแบบ remote ทุก scenario
  - `CFG-06`: ค่าเพดานแก้ผ่าน `config.set` ไม่ได้
  - `CFG-07`: `config.set` ที่ revision เก่าถูกปฏิเสธ
  - `PKG-01/BAT-01` อัตโนมัติผ่าน `test-install.bat`
- **ใช้ provider ปลอมทั้งหมด** การรันจริงแยกเป็นรอบที่ owner อนุมัติ

## deploy
- ไม่มีการ deploy ทุกอย่างอยู่ใน branch เฟส พร้อมหลักฐาน FULL ต่อ candidate ไม่มี merge อัตโนมัติ
- zip ใช้ได้เฉพาะการทดสอบของ owner เองจนกว่า G12 จะผ่าน (MAC-APP-011)

## ทางเลือกที่ยังไม่ทำ
- **Web UI ผ่าน HTTP ในเครื่อง:** ADR-020 ปฏิเสธ loopback TCP ไว้ เพราะ sandbox เข้าถึงได้ ถ้าต้องการต้องเปิด ADR ใหม่
- **PyInstaller, EXE, MSIX:** owner ปฏิเสธแล้ว (MAC-APP-011) MSIX ยังทำให้ path เสมือน (`paths.py:60`) จึงไม่ใช้
- **ระบบ plug-in ที่โหลด engine จากภายนอก (entry points):** ยังไม่จำเป็น และเสี่ยงต่อการโหลดโค้ดที่ไม่เชื่อถือ ใช้ registry ในโค้ดก่อน (ไว้ P13)
- **ให้ engine รันเป็น process แยกตัวละ process:** ADR-002 เลือก modular monolith ไว้ จะแยกเฉพาะจุดที่มีเหตุผลด้านความปลอดภัย (provider, verification)
- **ติดตั้งผ่าน `pip install` จาก PyPI:** โปรเจกต์ตั้ง `Private :: Do Not Upload` ไว้ และการแจกจ่ายยังต้องรอ G12

## สิ่งที่ owner ต้องทำ
1. **อนุมัติทิศทางนี้** เพื่อใช้เป็นแนวทางของแผน P06 (PR 1–5) และเฟส P10/P12 (PR 6)
2. **ตอบหนึ่งคำถามที่ติดอยู่:** v1.0 ต้องการ UI แบบไหนนอกจาก CLI และ Desktop (Qt) ถ้าต้องการ Web UI จะต้องเปิด ADR ใหม่แทน ADR-020

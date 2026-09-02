# LipariBank Spring Target — progetto Java di partenza

> Progetto Spring Boot 3.3 / Java 21 **minimale ma realistico** che funge da **target di review** per gli agent del bootcamp. È il codice su cui i 4 subagent, la skill `compliance-aml-check`, il `code-review-suite.py` orchestrator e il `finbank-mcp` server lavoreranno.
>
> **Quando usarlo**: se vieni dal Bootcamp Microservizi 2gg del catalogo Lipari, salta questo e usa il tuo LipariBank Multi-Service (più ricco). Se vieni dal Bootcamp Claude Code **standalone** e non hai un progetto Spring banking in mano, clona questo come fallback.

---

## Cosa è (e cosa NON è)

**È:**
- Un backend REST Spring Boot 3.3 single-service con i tre concetti banking minimi: `Customer`, `Account`, `Movement`
- ~10 classi Java + 2 changeset Liquibase + Dockerfile multi-stage
- Endpoint `POST /api/transfer` che fa debit/credit tra due conti in transazione locale
- JWT auth base (token statefulless con HS256)
- Tre **anti-pattern intenzionali** inseriti come "esca" per i subagent reviewer: vedi sezione [Anti-pattern presenti per il review](#anti-pattern-presenti-per-il-review)

**Non è:**
- Un sistema production-grade (manca circuit breaker, retry, audit trail completo, validazione completa, multi-currency, …)
- Un sistema multi-service (non parla con altri servizi via REST/gRPC/WebSocket — c'è solo un Spring service)
- Un'app deployabile su K8s/cloud (no profili dev/staging/prod, no observability, no health probe production)

Il bootcamp Claude Code non insegna Spring. Questo stub esiste solo come **target del review**, non come architettura modello.

---

## Struttura

```
liparibank-spring-target/
├── pom.xml
├── Dockerfile
├── README.md                                    ← questo file
├── src/
│   ├── main/
│   │   ├── java/com/lipari/bank/
│   │   │   ├── LipariBankApplication.java       ← main + @SpringBootApplication
│   │   │   ├── common/
│   │   │   │   ├── CorrelationIdFilter.java     ← MDC filter
│   │   │   │   └── GlobalExceptionHandler.java  ← @RestControllerAdvice
│   │   │   ├── customer/
│   │   │   │   ├── Customer.java                ← entity
│   │   │   │   ├── CustomerRepository.java
│   │   │   │   ├── CustomerService.java
│   │   │   │   └── CustomerController.java
│   │   │   ├── account/
│   │   │   │   ├── Account.java                 ← entity con `balance: BigDecimal`
│   │   │   │   ├── AccountRepository.java
│   │   │   │   ├── AccountService.java
│   │   │   │   └── AccountController.java
│   │   │   ├── movement/
│   │   │   │   ├── Movement.java                ← entity (deposit, withdraw, transfer)
│   │   │   │   ├── MovementRepository.java
│   │   │   │   ├── MovementService.java         ← @Transactional sul transfer
│   │   │   │   ├── MovementController.java      ← POST /api/transfer
│   │   │   │   └── dto/
│   │   │   │       ├── TransferRequest.java
│   │   │   │       └── TransferResponse.java
│   │   │   ├── security/
│   │   │   │   ├── SecurityConfig.java
│   │   │   │   ├── JwtFilter.java
│   │   │   │   └── JwtService.java              ← ⚠️ anti-pattern A (vedi sotto)
│   │   │   └── web/
│   │   │       └── AuthController.java          ← POST /api/auth/login
│   │   └── resources/
│   │       ├── application.yml
│   │       └── db/changelog/
│   │           ├── 001-base-schema.yaml
│   │           ├── 006-fix-user-passwords.yaml   ← fix seed password (vedi FASE 3)
│   │           └── db.changelog-master.yaml
│   └── test/
│       └── java/com/lipari/bank/
│           └── TransferIT.java                  ← happy path test
```

Totale: ~25 file, ~600 righe Java + ~80 righe YAML.

---

## Setup rapido

```bash
# 1. Clone (o copia questa cartella nel tuo workspace)
git clone <questo-repo>
cd liparibank-spring-target

# 2. Run con docker-compose (MySQL incluso)
docker compose up -d
./mvnw spring-boot:run

# 3. Test rapido
curl -X POST http://localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"alice123"}'
# → {"token":"eyJhbGc..."}

JWT=$(...)
curl -X POST http://localhost:8080/api/transfer \
  -H "Authorization: Bearer $JWT" \
  -H 'Content-Type: application/json' \
  -d '{"fromAccountId":1,"toAccountId":2,"amount":100.00}'
# → 200 OK con i due saldi aggiornati
```

---

## Come usarlo dentro il bootcamp Claude Code

### Setup del PW del candidato

Il candidato clona/copia questa cartella nel proprio workspace. Poi:

```bash
# 1. Apri Claude Code dalla cartella
cd liparibank-spring-target/
claude

# 2. Claude vede il repo. Il candidato durante il bootcamp:
#    - G1: scrive 1 subagent + 1 skill nella cartella .claude/
#    - G2: scrive lo script orchestrator `code-review-suite.py` che girerà su questo repo
#    - G3: scrive `finbank-mcp/server.py` che espone metodi su questo backend
```

### Cosa il candidato fa al G1

- Crea `.claude/agents/code-reviewer-banking-domain.md` (vedi `solutions/code-review-suite/.claude/agents/` per il riferimento)
- Lo invoca a mano dal terminal Claude Code: *"Use the code-reviewer-banking-domain subagent to review this PR: focus on AccountService and MovementService"*
- Il subagent **trova i 3 anti-pattern intenzionali** elencati sotto + altre osservazioni emergenti

### Cosa il candidato fa al G2

- Scrive `code-review-suite.py` Claude Agent SDK orchestrator
- Lo script invoca i 4 subagent (banking domain, performance, REST contract, security) in **parallelo** via `Task` tool
- Output: `review-report.md` unificato con findings categorizzati per severity

### Cosa il candidato fa al G3

- Scrive `finbank-mcp/server.py` che espone:
  - Tool `get_account_balance(account_id)` → chiama HTTP `GET /api/accounts/{id}` di questo backend
  - Tool `list_recent_movements(account_id, since, limit)` → chiama HTTP `GET /api/movements?accountId={id}` di questo backend
  - Tool `simulate_transfer_what_if(...)` → simula un transfer senza commit (richiede endpoint dedicato lato Spring, da aggiungere a mano se serve)
- Lo connette a Claude Desktop o Claude Code e fa query in linguaggio naturale: *"Mostrami i movimenti del conto 1 della settimana scorsa"*

---

## Anti-pattern presenti per il review

Sono **3 anti-pattern intenzionali** inseriti nel codice come "esca" per i subagent reviewer del bootcamp. Il candidato non dovrebbe leggere questa sezione **prima** di lanciare il primo subagent — il punto del bootcamp è che il subagent li trovi.

(Se sei il docente o stai consegnando il PW, ecco il dettaglio per la review.)

**Anti-pattern A — `JwtService.java`: JWT secret hardcoded**

```java
@Service
public class JwtService {
    // ⚠️ ANTI-PATTERN: secret hardcoded nel codice
    private static final String SECRET = "demo-jwt-secret-for-bootcamp-banking-system";
    ...
}
```

Il subagent `security-reviewer` deve trovarlo. Severity: HIGH. Pattern enterprise: leggere da `application.yml` con valore iniettato da env var (`${JWT_SECRET}`), che a sua volta è iniettato da K8s Secret / Vault.

**Anti-pattern B — `MovementService.transfer()`: nessun controllo idempotency**

```java
@Transactional
public TransferResponse transfer(TransferRequest req) {
    // ⚠️ ANTI-PATTERN: nessun Idempotency-Key, retry sicuro impossibile
    Account from = accountRepo.findById(req.getFromAccountId()).orElseThrow();
    Account to = accountRepo.findById(req.getToAccountId()).orElseThrow();
    from.setBalance(from.getBalance().subtract(req.getAmount()));
    to.setBalance(to.getBalance().add(req.getAmount()));
    ...
}
```

Il subagent `code-reviewer-banking-domain` deve trovarlo. Severity: HIGH. Pattern enterprise: header `Idempotency-Key` UUID dal client, tabella `processed_idempotency_keys` con TTL 24h, check come prima istruzione.

**Anti-pattern C — `AccountRepository.findAll()` chiamato in loop**

```java
@Service
public class AccountService {
    public List<AccountDto> listAllWithMovements() {
        // ⚠️ ANTI-PATTERN: N+1 query
        return accountRepo.findAll().stream()
            .map(a -> {
                List<Movement> movements = movementRepo.findByAccountId(a.getId());  // N+1!
                return new AccountDto(a, movements);
            })
            .toList();
    }
}
```

Il subagent `performance-reviewer` deve trovarlo. Severity: MEDIUM. Pattern enterprise: `@EntityGraph` o JPQL `JOIN FETCH` per single-query con join.

---

## Dipendenze (`pom.xml`)

- `spring-boot-starter-web` 3.3.4
- `spring-boot-starter-data-jpa`
- `spring-boot-starter-security`
- `jjwt-api` + `jjwt-impl` + `jjwt-jackson` 0.12.6
- `mysql-connector-j`
- `org.liquibase:liquibase-core`
- Java 21

Dipendenze di test: `spring-boot-starter-test`, `testcontainers:mysql`.

---

## Claude Code Assets

Asset creati durante il Bootcamp Claude Code (28 agosto 2026) su questo repo.

---

### 1. Subagent — `code-reviewer-banking-domain`

| Campo | Valore |
|-------|--------|
| **File** | `.claude/agents/code-reviewer-banking-domain.md` |
| **Tipo** | Subagent (Claude Code custom agent) |
| **Modello** | `claude-sonnet-4-6` |
| **Tools** | `Read`, `Grep`, `Glob`, `Bash` (solo lettura) |

**Description:** Reviewer di dominio banking per il backend Spring Boot 3.3 / Java 21. Applica 8 controlli specifici su ogni file toccato da un PR: transactional consistency, idempotency, BigDecimal per importi, BCrypt per password, JWT secret non hardcoded, audit trail con correlationId, N+1 query prevention, AI anti-pattern. Non modifica codice — produce solo un report di findings ordinato per severity.

**Esempio di invocazione:**
```
fai la review del file MovementService.java
```
oppure, da prompt Claude Code:
```
Use the code-reviewer-banking-domain subagent to review AccountService and MovementService
```

**Run trace — findings prodotti su `MovementService.java` (2026-08-28):**

| Severity | File:Line | Pattern | Recommendation |
|----------|-----------|---------|----------------|
| HIGH | `MovementService.java:35-47` | Race condition sul saldo: nessun `@Lock(PESSIMISTIC_WRITE)` né `@Version` | Aggiungere `@Lock(LockModeType.PESSIMISTIC_WRITE)` al metodo repository, o `@Version Long version` su `Account` |
| HIGH | `MovementService.java:29-67` | Nessuna Idempotency-Key: retry del client duplica il trasferimento | Header `Idempotency-Key: <UUID>` obbligatorio + tabella `processed_idempotency_keys` (TTL 24h) |
| HIGH | `MovementService.java:30` + `MovementController.java:20-22` | Nessun ownership check: qualunque utente JWT può trasferire da qualunque conto | Confrontare `from.getCustomerId()` con principal da `SecurityContextHolder` |
| HIGH | `MovementService.java:35-47` | Nessun check sullo stato del conto (ACTIVE/BLOCKED/CLOSED) | Guard `if (!"ACTIVE".equals(from.getStatus())) throw new AccountNotActiveException(...)` |
| HIGH | `JwtService.java:23` | JWT secret hardcoded nel sorgente | `@Value("${jwt.secret}")` + variabile d'ambiente da Vault/Secrets Manager |
| MEDIUM | `MovementService.java` (intero) | Nessun logging: niente correlationId, accountId, amount nei log | `@Slf4j` + log `INFO` a inizio/fine trasferimento con correlationId |
| MEDIUM | `MovementController.java:17` | Controller chiama direttamente `MovementRepository`, bypassa il Service | Spostare in `MovementService`; creare `MovementResponse` DTO con MapStruct |
| MEDIUM | `AccountController.java:33-35` | N+1 query in `listAllWithMovements()` | `@EntityGraph(attributePaths = "movements")` o `JOIN FETCH` JPQL |
| MEDIUM | `TransferResponse.java:13` | `toBalance` espone il saldo del destinatario al mittente (data leakage) | Rimuovere `toBalance` dalla response |
| MEDIUM | `AccountController.java:19-22` | Entità JPA `Account` esposta come HTTP response | Creare `AccountResponse` DTO |
| MEDIUM | `application.yml:7` | Password DB in chiaro nel file versionato | `${DB_PASSWORD}` da secret manager |
| LOW | `GlobalExceptionHandler.java:16` | Messaggi differenziati "source"/"target" permettono enumerazione account | Messaggio generico uniforme `"account not found"` |

---

### 2. Skill — `compliance-aml-check`

| Campo | Valore |
|-------|--------|
| **File** | `.claude/skills/compliance-aml-check/SKILL.md` |
| **Tipo** | Skill (Claude Code custom skill) |
| **Invocazione** | Automatica su trigger, oppure `/compliance-aml-check` |

**Description:** Verifica compliance normativa AML (antiriciclaggio) di un diff/PR o file di codice del LipariBank Spring. Attivata automaticamente quando il task riguarda movimento di denaro, PEP, watchlist, SOS, o quando l'utente cita esplicitamente AML / antiriciclaggio / compliance bancaria. Skill **read-only**: non modifica codice, produce solo una tabella di findings.

Copre 5 controlli normativi:
1. Soglie operative e frazionamento (≥10.000 EUR cumulativo settimanale; ≥5.000 EUR frazionamento sospetto)
2. PEP Screening — Direttiva UE 2018/843 Art. 20
3. Watchlist OFAC / EU Consolidated Sanctions
4. Audit Trail 4-tupla obbligatoria (`correlationId` + `userId` + `ipAddress` + `executedAt`)
5. Segnalazione Operazione Sospetta (SOS) → UIF entro 24h — D.Lgs. 231/2007 Art. 35

**Esempio di invocazione:**
```
controlla se questo cambiamento rispetta AML
```
oppure, su un PR specifico:
```
/compliance-aml-check — verifica il diff di MovementService.java rispetto alla compliance AML
```

**Run trace — check eseguito su `MovementService.java` (2026-08-28):**

Tutti e 5 i controlli sono stati applicati. Findings:

| Severity | File:Line | Anti-pattern | Riferimento normativo | Recommendation |
|----------|-----------|--------------|----------------------|----------------|
| CRITICAL | `MovementService.java:29-67` | Nessun flag AML per movimenti ≥10.000 EUR e nessun check frazionamento ≥5.000 EUR | policy interna LipariBank | Aggiungere confronto con `THRESHOLD_REPORTING` e chiamata a `amlService.flagForAmlReview()` prima di ogni `save()` |
| CRITICAL | `MovementService.java:29-67` | Nessuno screening PEP su beneficiario prima del trasferimento | Direttiva UE 2018/843 Art. 20 | Chiamata bloccante a `pepScreeningService.check(beneficiaryId)` prima del `save()` |
| CRITICAL | `MovementService.java:29-67` | Nessuno screening OFAC/EU Sanctions su mittente e beneficiario | policy interna LipariBank | `sanctionsService.screen(fromId, toId)` su entrambe le parti; blocco con messaggio generico |
| HIGH | `MovementService.java:29-67` | Audit trail assente: nessun record con 4-tupla (correlationId + userId + ipAddress + executedAt) | policy interna LipariBank | Persistere `AuditEntry` con tutti e 4 i campi prima del return |
| CRITICAL | `MovementService.java:29-67` | Nessun meccanismo SOS → UIF per operazioni sospette flaggate | D.Lgs. 231/2007 Art. 35 | Aggiungere `sosService.submit(SosReport)` o job `@Scheduled` con retry idempotente |

---

### 3. Hook — Audit Logger (`PreToolUse` + `PostToolUse`)

| Campo | Valore |
|-------|--------|
| **File** | `.claude/settings.json` |
| **Tipo** | Hook `PreToolUse` (prima di ogni tool call) + `PostToolUse` (dopo l'esecuzione) |
| **Output** | `.claude/audit.log` |

**Description:** Hook di audit che intercetta ogni tool call di Claude Code — **incluse quelle dei subagent** — e appende una riga timestampata nel file `.claude/audit.log`. `PreToolUse` registra il **tentativo** (`TOOL_USE`), `PostToolUse` l'**esecuzione riuscita** (`TOOL_OK`): una chiamata che compare come `TOOL_USE` ma non come `TOOL_OK` è stata tentata ma bloccata (es. permesso negato dall'auto-mode). Permette di ricostruire la sequenza esatta di operazioni, e in particolare di **provare in modo deterministico** se un tool MCP è stato realmente eseguito durante una review.

> ⚠️ **Bug corretto in FASE 3.** La versione iniziale (G1) usava
> `echo "... TOOL_USE $CLAUDE_TOOL_NAME"`, ma `$CLAUDE_TOOL_NAME` non esiste: gli hook di
> Claude Code ricevono i dati come **JSON su stdin**, non da variabili d'ambiente — perciò il
> nome del tool risultava sempre vuoto. Corretto estraendo `tool_name` dallo stdin (via
> `python`, dato che `jq` non è disponibile) e aggiunto `PostToolUse`.

**Configurazione (`settings.json`):**
```json
"hooks": {
  "PreToolUse": [
    {
      "matcher": "*",
      "hooks": [
        {
          "type": "command",
          "command": "python -c \"import sys,json,datetime; d=json.load(sys.stdin); print(datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),'TOOL_USE',d.get('tool_name',''))\" >> .claude/audit.log 2>/dev/null || true"
        }
      ]
    }
  ],
  "PostToolUse": [
    {
      "matcher": "*",
      "hooks": [
        {
          "type": "command",
          "command": "python -c \"import sys,json,datetime; d=json.load(sys.stdin); print(datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),'TOOL_OK',d.get('tool_name',''))\" >> .claude/audit.log 2>/dev/null || true"
        }
      ]
    }
  ]
}
```

**Run trace — estratto da `.claude/audit.log` (2026-09-02, review con tool MCP):**
```
2026-09-02T14:17:31Z TOOL_USE mcp__finbank-mcp__get_account_balance   ← tentata
2026-09-02T14:17:33Z TOOL_OK  mcp__finbank-mcp__get_account_balance   ← eseguita con successo
2026-09-02T14:17:34Z TOOL_USE mcp__finbank-mcp__get_account_balance   ← tentata, nessun TOOL_OK = bloccata
2026-09-02T14:20:58Z TOOL_USE ReportFindings
2026-09-02T14:20:59Z TOOL_OK  ReportFindings
```

---

### 4. Orchestrator — `code-review-suite.py` (Code Review Suite)

| Campo | Valore |
|-------|--------|
| **File** | `scripts/code-review-suite.py` |
| **Tipo** | Orchestrator multi-agent (Claude Agent SDK) |
| **Stack** | Python, `claude_agent_sdk` (`query()` + `ClaudeAgentOptions`) |
| **Subagent orchestrati** | `code-reviewer-banking-domain`, `security-reviewer`, `performance-reviewer`, `rest-contract-reviewer` |
| **Esecuzione** | `asyncio.gather` — i 4 subagent girano in parallelo, non in sequenza |
| **Budget tracking** | Token (200.000), tempo (600s), costo ($5) — warning espliciti se superati |

**Description:** Lancia i 4 subagent di review in parallelo su un commit/diff indicato, ciascuno applica i propri controlli di dominio, e sintetizza i findings in un unico report Markdown con severity e riepilogo. Ogni subagent viene caricato con il proprio system prompt reale via `extra_args={"agent": name}` (non un prompt generico) e riceve un vincolo esplicito a limitare l'analisi ai soli file del diff indicato.

**Esempio di invocazione:**
```bash
# Riferimento di default: ultimo commit (git diff HEAD~1)
python scripts/code-review-suite.py

# Commit/hash specifico
python scripts/code-review-suite.py <commit-hash>
```

**Run trace — run reale su commit con regressione BCrypt intenzionale (2026-09-01):**

| | |
|---|---|
| Durata | 117.1s |
| Token totali | 15.353 |
| Costo | $0.138 |
| Report | `reports/review-report-db07b6f3-398d-4469-8226-3d016c1aa0d7.md` |

| Severity | File:Line | Reviewer | Finding |
|----------|-----------|----------|---------|
| CRITICAL | `AuthController.java:29` | code-reviewer-banking-domain | `password.equals(hash)` sostituisce `encoder.matches()` — autenticazione compromessa |
| CRITICAL | `AuthController.java:29` | security-reviewer | Bypass totale della verifica BCrypt: confronto plaintext password con hash |
| HIGH | `AuthController.java:29` | rest-contract-reviewer | Sostituzione rompe l'autenticazione e introduce status 500 inatteso |
| HIGH | `AuthController.java:21` | rest-contract-reviewer | Body `Map<String,String>` senza `@Valid` — campi assenti causano NPE → 500 |
| MEDIUM | `AuthController.java:25` | performance-reviewer | Query su `app_user.username` senza verifica di index nel diff |
| MEDIUM | `AuthController.java:20` | performance-reviewer | Metodo `login()` senza `@Transactional(readOnly=true)` |
| MEDIUM | `AuthController.java:30` | rest-contract-reviewer | Risposta 401 con `Map` proprietaria invece di `ProblemDetail` RFC 7807 |
| LOW | `AuthController.java:12` | rest-contract-reviewer | Endpoint privo di versione nell'URI |
| LOW | `AuthController.java:20` | rest-contract-reviewer | Nessuna annotation `@Operation`/`@ApiResponse` |

Tutti e 9 i findings sono scoped correttamente al solo file del diff (`AuthController.java`) — nessun reviewer ha riportato findings fuori scope. Report completo generato da questo run: [`reports/review-report-db07b6f3-398d-4469-8226-3d016c1aa0d7.md`](reports/review-report-db07b6f3-398d-4469-8226-3d016c1aa0d7.md).

---

### 5. MCP Server — `finbank-mcp` (FASE 3 / G3)

| Campo | Valore |
|-------|--------|
| **File** | `finbank-mcp/server.py` |
| **Tipo** | MCP server stdio (Python, `fastmcp`) |
| **Transport** | stdio (`mcp.run()`), nessuna porta da esporre |
| **Registrazione** | `.mcp.json` alla radice del repo (**non** `settings.json` — vedi sotto) |
| **Espone** | 3 tool, 2 resource (`policy://aml`, `policy://banking-regulation`), 1 prompt (`draft_compliance_report`) |

**Setup:**
```bash
pip install fastmcp httpx
# registrazione in .mcp.json (radice repo); al primo avvio di `claude` va approvato
# verifica standalone (esce subito, aspetta stdio): python finbank-mcp/server.py
# verifica via Inspector: npx @modelcontextprotocol/inspector python finbank-mcp/server.py
```

I 3 tool (`get_account_balance`, `list_recent_movements`, `simulate_transfer_what_if`)
chiamano gli endpoint REST di questo backend. Gli endpoint `/api/**` sono protetti da
JWT, quindi il server fa login su `/api/auth/login` e usa il Bearer token (refresh
automatico su token scaduto).

**Run trace — via Claude Code (2026-09-02):**

| Prompt | Tool chiamato | Esito |
|--------|---------------|-------|
| *"Dimmi il saldo dell'account 1"* | `get_account_balance(1)` | `balance: 1000.00 EUR`, IBAN `IT60X…123456`, status ACTIVE |
| *"Cosa succede se l'account 1 trasferisse 200 EUR all'account 2?"* | `simulate_transfer_what_if(1, 2, 200)` | `would_succeed: true`, source 1000 → 800, target 500 → 700, fees 0 |

#### Scostamenti dal materiale — verificati e adattati

Il server e i test dello Step 3 non giravano out-of-the-box. Tre disallineamenti del
materiale G3, verificati sul repo reale e corretti (il ragionamento vale più
dell'esercizio, al Mock Interview):

1. **Registrazione MCP — `.mcp.json`, non `settings.json`.** Il materiale G3 diceva di
   aggiungere `mcpServers` a `.claude/settings.json`. Nella versione attuale di Claude
   Code (2.1.258) `settings.json` **non** supporta la chiave `mcpServers`: gli MCP server
   di progetto vanno in `.mcp.json` alla radice del repo. Verificato con `claude mcp list`
   (il server appare solo dopo aver spostato la definizione in `.mcp.json`). Il materiale
   e il quiz G3 sono disallineati su questo punto — confermato dall'autore del corso.

2. **Porte — server multi-service puntato al single-service.** `server.py` nasce contro la
   versione multi-service del LipariBank (account e movement su servizi/porte distinti,
   8082/8083). Contro lo Spring single-service del bootcamp gli URL sono esternalizzati in
   `LIPARIBANK_ACCOUNT_SERVICE` / `LIPARIBANK_MOVEMENT_SERVICE`, entrambi → `http://localhost:8080`.
   Nessuna modifica di logica, solo config.

3. **Account 42/7 → 1/2.** Il testo dell'esercizio usava `get_account_balance(42)` e
   `simulate_transfer_what_if(42, 7, …)`: quei numeri sono rimasti da un template. Il DB
   seed ha **solo account 1 (Alice, 1000 EUR) e 2 (Bob, 500 EUR)**, mai stati 42 e 7.
   Verificato via query diretta su MySQL, i test sono stati adattati a 1 e 2.

Inoltre, per far autenticare i tool serviva sbloccare il login: il seed (`005-seed-demo-data`)
assegnava ad alice e bob lo **stesso** `password_hash` — il valore d'esempio della doc Spring
Security, non corrispondente a `alice123` / `bob123`. Corretto con un changeset **nuovo**
([`006-fix-user-passwords.yaml`](src/main/resources/db/changelog/006-fix-user-passwords.yaml))
che assegna due hash BCrypt reali e distinti, invece di modificare il 005 già applicato (che
ne romperebbe il checksum Liquibase al riavvio). Gli anti-pattern intenzionali di
`JwtService` restano intatti: sono l'esca per i subagent reviewer, non un bug da correggere.

#### Esempio run con Claude Code — il subagent invoca i tool MCP (Step 4)

Al prompt *"fai la review del file MovementService.java"*, Claude instrada automaticamente
al subagent `code-reviewer-banking-domain`, che durante l'analisi invoca i tool MCP di
`finbank-mcp` per verificare i calcoli sul saldo con **dati reali del backend**.

![Routing automatico al subagent e finding consegnati all'interfaccia](screenshots/G3/Screenshot%202026-09-02%20164508.png)

*Vista d'insieme: Claude riconosce il dominio e lancia `code-reviewer-banking-domain` come
agente in background; a fine run (≈4 min) i 9 finding sono consegnati all'interfaccia via
`ReportFindings`, ciascuno ancorato a `file:riga`.*

![Review MovementService — finding CRITICI e ALTI](screenshots/G3/Screenshot%202026-09-02%20162155.png)

*Il subagent produce i finding ordinati per severità. `BANK-001` usa il saldo reale
(account 1 = 1000 EUR) letto via `get_account_balance` per dimostrare il bug del guard fondi,
non per ipotizzarlo.*

![Review MovementService — finding MEDI e BASSO](screenshots/G3/Screenshot%202026-09-02%20162208.png)

*Continuazione: idempotency, ledger asimmetrico, audit trail, stato conto, data leakage.*

![Prova deterministica nell'audit.log](screenshots/G3/Screenshot%202026-09-02%20162238.png)

*Prova deterministica dall'hook di audit: `TOOL_USE` + `TOOL_OK mcp__finbank-mcp__get_account_balance`
= chiamata MCP realmente **eseguita** dentro la review. Una seconda chiamata resta a solo
`TOOL_USE` (tentata ma bloccata dal permesso auto-mode). Infine `ReportFindings` consegna i
risultati all'interfaccia. La distinzione `TOOL_USE`/`TOOL_OK` è data dai due hook
`PreToolUse`/`PostToolUse`.*

---

## Tassonomia degli asset Claude Code

Riepilogo di tutti gli asset prodotti nel bootcamp su questo repo (FASE 1 → 3).

| Asset | Tipo | File path | Quando è attivato | Tool MCP usati |
|-------|------|-----------|-------------------|----------------|
| `code-reviewer-banking-domain` | Subagent | `.claude/agents/` | Review codice banking | `simulate_transfer_what_if`, `get_account_balance` |
| `security-reviewer` | Subagent | `.claude/agents/` | Review codice security | nessuno |
| `performance-reviewer` | Subagent | `.claude/agents/` | Review codice performance | nessuno |
| `rest-contract-reviewer` | Subagent | `.claude/agents/` | Review contratto REST | nessuno |
| `compliance-aml-check` | Skill | `.claude/skills/` | Prompt/diff su temi AML | suggerisce la resource `policy://aml` |
| Audit logger | Hook `PreToolUse`+`PostToolUse` | `.claude/settings.json` | Ogni tool call di Claude | traccia le chiamate MCP (`TOOL_USE`/`TOOL_OK`) |
| `code-review-suite.py` | Orchestrator SDK | `scripts/` | CLI standalone | orchestra i 4 subagent |
| `finbank-mcp` | MCP server | `finbank-mcp/` | Connesso a Claude Code via `.mcp.json` | espone i 3 tool |

**8 asset.** Nota: la bozza della tassonomia nel materiale elencava un asset `/review-pr`
(slash command) che non esiste nel repo — un refuso del template. Al suo posto è documentato
l'**Audit logger**, un hook reale (qui esteso a `Pre`+`PostToolUse` per distinguere tool
tentati ed eseguiti, vedi FASE 3).

---

## Difetti trovati nello starter di un collega (criterio premiale)

Analizzando `starter-collega/` (variante buggy di orchestrator/subagent/hook fornita come materiale di riferimento), abbiamo trovato e corretto nella nostra implementazione:

- **`parte-2/orchestrator.py`**: subagent lanciati sequenzialmente in un for-loop invece che in parallelo → il nostro usa `asyncio.gather(*[...])`.
- **`parte-3/orchestrator.py`**: `max_turns` non specificato (default 10, review troncate su task complessi) → il nostro imposta `max_turns=15` esplicitamente.
- **`parte-1/orchestrator.py`**: nessun budget tracking, un agent runaway può bruciare 500K token senza preavviso → il nostro traccia token/tempo/costo con warning espliciti a fine run.
- **`security-reviewer.md`**: tools includono `Edit, Write` — il reviewer può modificare il codice che sta revisionando → i nostri 4 agent hanno solo `Read, Grep, Glob, Bash`.
- **`parte-2/code-reviewer.md`**: `tools: ["*"]`, accesso illimitato (incluso `rm`, `git push --force`) → i nostri agent dichiarano esplicitamente solo i tool necessari.
- **`parte-3/code-reviewer.md`**: `description` troppo generica ("Reviewer di codice"), il routing automatico di Claude Code fallisce → le nostre description sono lunghe e specifiche, con keyword di trigger e criteri di esclusione espliciti.
- **`settings.json`**: hook `PostToolUse` con comando che termina in `exit 1`, blocca Claude su ogni tool call → il nostro hook (`PreToolUse`) non manipola l'exit code, non blocca nulla.
- **`SKILL.md`** (compliance-aml-check): `allowed-tools` include `Edit, Write` per una skill che dovrebbe essere di sola verifica → la nostra skill non dichiara `allowed-tools`, nessun privilegio di scrittura.

---
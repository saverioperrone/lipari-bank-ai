# Code Review Suite — Run `a125f7e2-57c2-42ef-af18-b4e9023f6391`

**Durata**: 204.7s  **Token**: 27,401  **Costo**: $0.247

---


## code-reviewer-banking-domain
_Review di dominio banking_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Il diff sostituisce `encoder.matches(password, hash)` con `password.equals(hash)`, confrontando la password in chiaro con il BCrypt hash memorizzato nel DB: tutti gli utenti legittimi risultano bloccati ("mypassword".equals("$2a$10$...") è sempre false), e un attaccante in possesso del BCrypt hash (leak DB, SQL injection su altro endpoint) può autenticarsi inviando l'hash come valore del campo password.
  - Fix: Ripristinare `encoder.matches(password, hash)` alla riga 29: il bean `PasswordEncoder encoder` è già iniettato correttamente via `@RequiredArgsConstructor` e non deve essere ignorato. La firma corretta è `!encoder.matches(password, hash)`, dove `password` è il valore in chiaro ricevuto dalla request e `hash` è il BCrypt hash letto dal DB.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Il metodo `login()` non produce alcuna riga di log — né per autenticazioni riuscite (username, timestamp) né per tentativi falliti (potenziale brute-force): in caso di incidente di sicurezza o indagine non è possibile ricostruire chi ha tentato di accedere e quando, e il `correlationId` presente nell'MDC non viene mai associato a un evento di autenticazione.
  - Fix: Aggiungere `@Slf4j` alla classe e loggare a livello INFO gli accessi riusciti (`log.info("[{}] Login OK: {}", correlationId, username)`) e a livello WARN i fallimenti (`log.warn("[{}] Login FAILED: username={}", correlationId, username)`), recuperando il correlationId dall'MDC (`MDC.get("correlationId")`). Non loggare mai la password.

## security-reviewer
_OWASP + Spring Security_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Rimozione BCrypt: confronto plaintext password == hash — introdotto nel diff
  - Fix: Ripristinare il confronto BCrypt usando il bean `PasswordEncoder` iniettato, che implementa `BCryptPasswordEncoder`. Il metodo `encoder.matches(rawPassword, encodedPassword)` gestisce correttamente la derivazione dell'hash e il confronto in tempo costante (prevenendo anche timing attacks).
- **[CRITICAL]** `src/main/java/com/lipari/bank/security/JwtService.java:23` — JWT secret hardcoded nel sorgente versionato
  - Fix: Leggere il secret da una variabile d'ambiente iniettata a runtime (K8s Secret, AWS Secrets Manager, HashiCorp Vault). In `application.yml` usare il placeholder `${JWT_SECRET}` — mai il valore in chiaro. In `JwtService` iniettare tramite `@Value`.
- **[HIGH]** `src/main/resources/application.yml:7` — Password del database in chiaro nel file di configurazione versionato
  - Fix: Sostituire il valore con placeholder di variabile d'ambiente; non committare mai credenziali in chiaro.
- **[HIGH]** `src/main/java/com/lipari/bank/movement/MovementService.java:30` — IDOR su transfer: nessuna verifica ownership dell'account sorgente
  - Fix: Prima di qualsiasi side-effect, verificare che il principal autenticato sia il proprietario dell'account sorgente.
- **[HIGH]** `src/main/java/com/lipari/bank/account/AccountController.java:19` — IDOR su GET /api/accounts/{id} e GET /api/movements: nessuna verifica ownership
  - Fix: In entrambi gli endpoint, dopo il recupero della risorsa, confrontare `resource.getCustomerId()` con l'ID del principal autenticato e restituire 403 in caso di mismatch.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/dto/TransferResponse.java:13` — toBalance espone il saldo aggiornato del conto beneficiario al mittente
  - Fix: Rimuovere `toBalance` da `TransferResponse`. Il DTO deve esporre solo i dati di pertinenza del mittente: `transferId`, `fromBalance` (il proprio saldo aggiornato), `status`.
- **[MEDIUM]** `src/main/java/com/lipari/bank/account/AccountController.java:19` — GET /api/accounts/{id} restituisce l'entità JPA Account direttamente, incluso customerId interno
  - Fix: Usare un DTO `AccountResponse` con soli i campi necessari all'interfaccia client: `id`, `iban`, `balance`, `currency`, `status`.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/MovementService.java:36` — Messaggi di errore distinti per account sorgente e destinatario consentono enumerazione
  - Fix: Usare un messaggio generico uniforme per entrambe le eccezioni. Il dettaglio (quale account, quale ruolo) deve restare solo nel log interno con `correlationId`.
- **[MEDIUM]** `src/main/java/com/lipari/bank/security/JwtFilter.java:32` — Silent catch su eccezioni JWT e authorities vuote nel SecurityContext
  - Fix: Loggare le eccezioni JWT a livello WARN e restituire 401 esplicito. Estrarre i ruoli/authorities dal claim JWT e popolarli nel SecurityContext.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Nessun rate limiting su /api/auth/login e /api/movements/transfer
  - Fix: Aggiungere `bucket4j-spring-boot-starter` con policy per IP su login e per userId su transfer. Loggare ogni violazione a WARN con correlationId.
- **[LOW]** `src/main/java/com/lipari/bank/security/SecurityConfig.java:30` — Actuator in permitAll e assenza di security header HTTP
  - Fix: Separare il matcher Actuator da auth, limitando il permitAll al solo `/actuator/health`. Aggiungere la configurazione degli header di sicurezza.

## performance-reviewer
_N+1, blocking I/O, pool tuning_

- **[MEDIUM]** `src/main/resources/application.yml:4` — Sezione spring.datasource.hikari assente — pool size al default di 10
  - Fix: Aggiungere una sezione hikari esplicita in application.yml calibrata sulla formula (core_count * 2) + spindle. Per una macchina a 4 core con storage SSD: pool massimo 20, idle minimo 5, connection-timeout 5 s per fallire veloce invece di aspettare 30 s.

## rest-contract-reviewer
_DTO + status code + OpenAPI_

- **[HIGH]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Regressione critica: password.equals(hash) confronta testo-in-chiaro con hash bcrypt — tutti i login validi ricevono 401
  - Fix: Ripristinare la chiamata a PasswordEncoder.matches() che confronta il plaintext contro l'hash bcrypt in modo sicuro e corretto.
- **[HIGH]** `src/main/java/com/lipari/bank/web/AuthController.java:21` — @RequestBody Map<String,String> senza DTO, @Valid o Bean Validation
  - Fix: Introdurre un DTO `LoginRequest` con @NotBlank sui campi e aggiungere @Valid al parametro del controller.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:32` — Success response restituita come Map<String,String> non tipizzato invece di DTO
  - Fix: Creare un record/classe LoginResponse con il campo tipizzato e usarlo come tipo di ritorno del controller.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:30` — Error response 401 usa Map proprietario invece di ProblemDetail RFC 7807
  - Fix: Usare Spring Boot 3.3 ProblemDetail per costruire la risposta di errore con i campi RFC 7807.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:12` — Endpoint /api/auth/login privo di versioning esplicito nell'URI
  - Fix: Prefissare il mapping con /v1/.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Nessuna annotation OpenAPI su AuthController; springdoc-openapi assente dal pom.xml
  - Fix: Aggiungere springdoc-openapi al pom.xml e annotare il controller con @Operation e @ApiResponse per ciascun status code possibile.

---

## Riepilogo

- CRITICAL: 3
- HIGH: 5
- MEDIUM: 9
- LOW: 3
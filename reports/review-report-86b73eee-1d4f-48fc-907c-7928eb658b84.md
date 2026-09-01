# Code Review Suite — Run `86b73eee-1d4f-48fc-907c-7928eb658b84`

**Durata**: 246.5s  **Token**: 30,077  **Costo**: $0.271

---


## code-reviewer-banking-domain
_Review di dominio banking_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — BCrypt verification rimosso: encoder.matches(password, hash) sostituito con password.equals(hash), confronto in chiaro tra password plaintext e hash BCrypt — la protezione crittografica è eliminata, tutti gli utenti legittimi sono bloccati (plaintext ≠ $2a$…), e qualunque attaccante con accesso in scrittura al DB può inserire una riga con password_hash = 'secret' e autenticarsi con 'secret'.
  - Fix: Ripristinare !encoder.matches(password, hash): il bean PasswordEncoder (BCryptPasswordEncoder) è già iniettato via @RequiredArgsConstructor alla riga 17; la riga corretta è `if (hash == null || !encoder.matches(password, hash))`.
- **[HIGH]** `scripts/code-review-suite.py:40` — permission_mode="acceptEdits" concede ai subagent di code-review il permesso di modificare i file del repository durante l'analisi: uno strumento di review passivo diventa un agente che può alterare codice sorgente, configurazione e segreti del progetto.
  - Fix: Rimuovere permission_mode o impostarlo al valore più restrittivo disponibile (es. "readonly" o omettere il parametro per usare il default); i subagent di review devono avere accesso esclusivamente in lettura tramite Read, Grep, Glob e Bash in sola lettura.
- **[MEDIUM]** `scripts/code-review-suite.py:136` — Il fallback pr_diff è la stringa letterale "git diff HEAD~1" anziché l'output del comando: invocando lo script senza argomenti, i quattro subagent ricevono la stringa di testo "git diff HEAD~1" come contenuto del diff, producono una review silenziosamente vuota/errata senza alcun errore visibile.
  - Fix: Sostituire il fallback con l'esecuzione effettiva del comando: `import subprocess` e poi `pr_diff = sys.argv[1] if len(sys.argv) > 1 else subprocess.check_output(["git", "diff", "HEAD~1"], text=True, cwd=str(Path(__file__).parent.parent))`; aggiungere gestione dell'eccezione CalledProcessError per input vuoto.

## security-reviewer
_OWASP + Spring Security_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — BCrypt sostituito con confronto plaintext — autenticazione completamente rotta
  - Fix: Ripristinare `encoder.matches(password, hash)` come era prima del commit. Le password devono sempre essere archiviate come hash BCrypt e il confronto deve usare il PasswordEncoder iniettato.
- **[CRITICAL]** `src/main/java/com/lipari/bank/security/JwtService.java:23` — JWT signing secret hardcoded nel sorgente versionato
  - Fix: Leggere il secret da proprietà esternalizzata iniettata a runtime via env var / K8s Secret / Vault. Non committare mai valori reali in application.yml.
- **[HIGH]** `src/main/resources/application.yml:7` — Password del database MySQL in chiaro nel file di configurazione versionato
  - Fix: Sostituire con riferimento a variabile d'ambiente; non committare mai il valore reale.
- **[HIGH]** `src/main/java/com/lipari/bank/movement/MovementService.java:30` — Nessun controllo di ownership sull'account sorgente nel trasferimento
  - Fix: Verificare l'ownership del conto sorgente prima di qualsiasi side-effect finanziario.
- **[HIGH]** `src/main/java/com/lipari/bank/account/AccountController.java:19` — GET /api/accounts/{id} restituisce qualsiasi conto senza verifica ownership
  - Fix: Aggiungere verifica di ownership prima di restituire il conto; usare un DTO senza campi interni JPA.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/dto/TransferResponse.java:13` — Campo toBalance espone il saldo del beneficiario al mittente
  - Fix: Rimuovere `toBalance` da `TransferResponse`. Restituire solo `transferId`, `fromBalance` e `status`.
- **[MEDIUM]** `src/main/java/com/lipari/bank/account/AccountController.java:19` — Entità JPA Account restituita direttamente — campi interni esposti
  - Fix: Usare un DTO dedicato `AccountResponse` con soli i campi necessari al client.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/MovementService.java:36` — Messaggi di errore differenziati per account sorgente vs destinatario consentono enumerazione
  - Fix: Usare un messaggio generico uniforme per entrambi i casi; loggare il dettaglio internamente con correlationId.
- **[MEDIUM]** `src/main/java/com/lipari/bank/security/SecurityConfig.java:30` — Pattern /actuator/** in permitAll troppo ampio rispetto all'esposizione Actuator configurata
  - Fix: Restringere il permitAll al solo `/actuator/health` e proteggere tutti gli altri endpoint Actuator con un ruolo dedicato.
- **[MEDIUM]** `src/main/java/com/lipari/bank/security/JwtFilter.java:32` — Eccezioni JWT silenziate — token invalidi non producono 401 esplicito e non vengono loggati
  - Fix: Loggare l'eccezione a livello WARN con correlationId e restituire 401 esplicitamente invece di proseguire.
- **[MEDIUM]** `src/main/java/com/lipari/bank/security/JwtFilter.java:30` — Authorities nel SecurityContext sempre vuote — @PreAuthorize basati su ruoli non funzioneranno mai
  - Fix: Estrarre il claim `roles` dal payload JWT e costruire le GrantedAuthority corrispondenti.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Nessun rate limiting su POST /api/auth/login — brute force e password spraying non bloccati
  - Fix: Aggiungere bucket4j-spring-boot-starter con policy 10 req/min per IP sull'endpoint di login; loggare a WARN ogni violazione con correlationId.
- **[MEDIUM]** `scripts/code-review-suite.py:36` — permission_mode='acceptEdits' su agente di review — strumento read-only può ora modificare file
  - Fix: Rimuovere `permission_mode='acceptEdits'` da uno strumento di sola lettura. Usare la modalità default (prompt interattivo) o impostare esplicitamente `permission_mode='default'`. Considerare di escludere esplicitamente i tool di scrittura dalla lista allowed_tools.

## performance-reviewer
_N+1, blocking I/O, pool tuning_

- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Endpoint di login senza @Transactional(readOnly = true) sul path di sola lettura JDBC
  - Fix: Aggiungere @Transactional(readOnly = true) al metodo login(). Anche su JdbcTemplate Spring imposta la connessione in readOnly, abilitando il routing verso read replica nei driver/proxy che lo supportano.

## rest-contract-reviewer
_DTO + status code + OpenAPI_

- **[HIGH]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Sostituzione encoder.matches con password.equals rende il 200 irraggiungibile per ogni client legittimo
  - Fix: Ripristinare l'uso di PasswordEncoder.matches per il confronto sicuro hash BCrypt vs plaintext. La chiamata corretta è `encoder.matches(password, hash)`, che gestisce internamente il salt estratto dall'hash.
- **[HIGH]** `src/main/java/com/lipari/bank/web/AuthController.java:21` — Map<String,String> come RequestBody senza @Valid: null password → NullPointerException → 500 anziché 400
  - Fix: Introdurre un DTO dedicato `LoginRequest` con @NotBlank su `username` e `password`, annotare il parametro del controller con `@Valid` per attivare la validazione automatica che restituisce 400 con messaggio strutturato se i campi sono assenti o vuoti.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:30` — Risposta di errore 401 con Map ad-hoc, non conforme RFC 7807
  - Fix: Usare Spring Boot 3.x ProblemDetail come formato unificato per tutti gli errori, incluso il 401 gestito direttamente nel controller. Il GlobalExceptionHandler dovrebbe essere aggiornato in modo coerente.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:12` — Endpoint /api/auth/login senza versione nell'URI
  - Fix: Aggiornare il base path a `/api/v1/auth` e documentare il versioning nel changelog API.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Nessuna annotation OpenAPI su POST /api/auth/login; springdoc assente nel pom.xml
  - Fix: Aggiungere dipendenza springdoc in pom.xml e annotare il controller con @Operation e @ApiResponse per ogni status code possibile (200, 400, 401).

---

## Riepilogo

- CRITICAL: 3
- HIGH: 6
- MEDIUM: 10
- LOW: 3
# Code Review Suite — Run `0d3a2de7-a4b4-492e-816a-65be98c8eda5`

**Durata**: 218.8s  **Token**: 23,881  **Costo**: $0.215

---


## code-reviewer-banking-domain
_Review di dominio banking_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Il confronto BCrypt corretto `encoder.matches(password, hash)` è stato sostituito con `password.equals(hash)`, comparando la password in chiaro con l'hash BCrypt: il confronto restituirà sempre `false` (nessun utente potrà mai autenticarsi) **oppure**, se il DB contenesse password in chiaro per errore di migrazione, consentirebbe l'accesso senza mai passare per l'hashing — breach di autenticazione completo in entrambi gli scenari.
  - Fix: Ripristinare la riga originale: `if (hash == null || !encoder.matches(password, hash))`. Il bean `PasswordEncoder` (BCrypt) è già iniettato nel costruttore e non richiede ulteriori modifiche.

## security-reviewer
_OWASP + Spring Security_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Bypass BCrypt: password verificata con .equals() invece di encoder.matches() — INTRODOTTO IN QUESTO DIFF
  - Fix: Ripristinare l'uso di PasswordEncoder.matches() che esegue la verifica bcrypt in tempo costante, resistente a timing attack.
- **[CRITICAL]** `src/main/java/com/lipari/bank/security/JwtService.java:23` — JWT signing secret hardcoded nel sorgente versionato
  - Fix: Leggere il secret tramite @Value da application.yml, dove il valore è una variabile d'ambiente iniettata a runtime da K8s Secret / Vault. Mai in chiaro in nessun file versionato.
- **[HIGH]** `src/main/resources/application.yml:7` — Password del datasource MySQL in chiaro in file versionato
  - Fix: Sostituire il valore con una variabile d'ambiente; non committare mai credenziali DB reali.
- **[HIGH]** `src/main/java/com/lipari/bank/movement/MovementService.java:30` — IDOR su transfer: nessuna verifica di ownership del conto sorgente
  - Fix: Prima di qualsiasi side-effect, verificare che il principal autenticato sia il proprietario del conto sorgente.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/dto/TransferResponse.java:13` — toBalance espone il saldo aggiornato della controparte al mittente
  - Fix: Rimuovere `toBalance` da `TransferResponse`; restituire solo i dati del mittente e il riferimento al trasferimento.
- **[MEDIUM]** `src/main/java/com/lipari/bank/account/AccountController.java:19` — Entità JPA Account restituita direttamente: customerId e campi interni esposti
  - Fix: Usare un DTO dedicato con soli i campi necessari al chiamante.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/MovementService.java:36` — Messaggi di errore differenziati per account sorgente vs destinazione consentono enumerazione
  - Fix: Usare un messaggio generico uniforme in entrambi i casi; i dettagli (quale ID, quale ruolo) restano solo nel log con correlationId.
- **[MEDIUM]** `src/main/java/com/lipari/bank/security/SecurityConfig.java:30` — /actuator/** esposto senza autenticazione — rischio di escalation se exposure aumenta
  - Fix: Limitare il permitAll al solo /actuator/health; proteggere /actuator/** con ruolo dedicato. Aggiungere security header di base.
- **[MEDIUM]** `src/main/java/com/lipari/bank/security/JwtFilter.java:32` — catch(Exception ignored) inghiotte silenziosamente eccezioni JWT: token scaduti/forgiati non loggati
  - Fix: Loggare l'eccezione a WARN con correlationId e restituire 401 esplicito invece di proseguire silenziosamente.
- **[LOW]** `src/main/java/com/lipari/bank/security/JwtFilter.java:30` — SecurityContext popolato con List.of() vuota: nessun ruolo nel contesto di sicurezza
  - Fix: Estrarre i ruoli dal claim JWT (es. claim `roles`) e costruire le GrantedAuthority corrispondenti.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Nessun rate limiting su /api/auth/login né su /api/movements/transfer
  - Fix: Aggiungere Bucket4j con policy per IP su login e per userId su transfer; loggare a WARN ogni violazione con correlationId.

## performance-reviewer
_N+1, blocking I/O, pool tuning_

- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:21` — Login endpoint esegue query JDBC senza @Transactional(readOnly = true)
  - Fix: Annotare il metodo login() con @Transactional(readOnly = true). Con JdbcTemplate, Spring aprirà una connessione marcata read-only, consentendo al driver JDBC (es. ProxySQL / MySQL Connector/J con replication datasource) di instradare verso replica. Rimuovere inoltre il campo encoder ora inutilizzato dopo il cambio introdotto nel diff.

## rest-contract-reviewer
_DTO + status code + OpenAPI_

- **[HIGH]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Regressione nel diff: password.equals(hash) rompe il login per tutti gli utenti validi → 401 dove il contratto garantisce 200
  - Fix: Ripristinare il confronto tramite PasswordEncoder.matches() che gestisce la verifica del hash BCrypt in modo corretto e sicuro.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:21` — POST /api/auth/login riceve Map<String,String> senza DTO né @Valid — nessuna validazione automatica
  - Fix: Creare un DTO `LoginRequest` con campi annotati `@NotBlank` e usare `@Valid` nel controller.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:30` — Risposta di errore 401 usa Map ad-hoc {"error":"..."} incompatibile con RFC 7807
  - Fix: Usare `ProblemDetail` di Spring Boot 3.3 per uniformare tutte le risposte di errore, incluso il 401.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:12` — Endpoint POST /api/auth/login privo di versione nell'URI
  - Fix: Aggiungere il segmento `/v1` al `@RequestMapping` base di ogni controller.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — POST /api/auth/login privo di @Operation e @ApiResponse; springdoc assente in pom.xml
  - Fix: Aggiungere la dipendenza springdoc in pom.xml e annotare l'endpoint con @Operation e @ApiResponse per ogni status code.

---

## Riepilogo

- CRITICAL: 3
- HIGH: 3
- MEDIUM: 9
- LOW: 3
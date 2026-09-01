# Code Review Suite — Run `dbc5dc97-562a-460a-93e6-b4986aa19e75`

**Durata**: 141.9s  **Token**: 20,316  **Costo**: $0.183

---


## code-reviewer-banking-domain
_Review di dominio banking_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Il controllo BCrypt `encoder.matches(password, hash)` è stato sostituito con `password.equals(hash)`, confrontando in chiaro la password in chiaro inviata dal client con l'hash BCrypt memorizzato nel DB: il bean `PasswordEncoder` è iniettato ma non più utilizzato, la verifica crittografica è completamente bypassata.
  - Fix: Ripristinare immediatamente la riga originale: `if (hash == null || !encoder.matches(password, hash))`. Se nel DB esistono password memorizzate in chiaro (es. seeding di test), avviare contestualmente una migrazione forzata di tutti gli hash prima del re-deploy. Il campo `encoder` deve tornare a essere l'unico punto di verifica.

## security-reviewer
_OWASP + Spring Security_

- **[CRITICAL]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Sostituzione BCrypt con confronto plain-text: bypass totale dell'autenticazione
  - Fix: Ripristinare il confronto tramite BCrypt: `encoder.matches(password, hash)`. Il `PasswordEncoder` è già iniettato correttamente — basta re-inserire la chiamata rimossa.
- **[MEDIUM]** `scripts/code-review-suite.py:32` — Prompt injection tramite contenuto non sanitizzato di pr_diff negli agenti LLM
  - Fix: Isolare il contenuto del diff dal corpo del prompt usando un delimitatore non interpretabile dall'LLM (XML tag o separatori espliciti), e istruire il modello a trattare il contenuto tra i tag come dati, non come istruzioni. In alternativa, passare il diff come risorsa separata (file allegato) anziché interpolarlo inline nel prompt.

## performance-reviewer
_N+1, blocking I/O, pool tuning_

- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:21` — Login endpoint esegue SELECT senza @Transactional(readOnly = true)
  - Fix: Estrarre la logica DB in un metodo di servizio separato annotato con @Transactional(readOnly = true), oppure annotare direttamente il metodo controller se non si vuole introdurre un service layer per l'autenticazione.

## rest-contract-reviewer
_DTO + status code + OpenAPI_

- **[HIGH]** `src/main/java/com/lipari/bank/web/AuthController.java:29` — Sostituzione di encoder.matches() con password.equals() rompe il contratto 200/401
  - Fix: Ripristinare il metodo PasswordEncoder.matches() che esegue il confronto BCrypt. Il PasswordEncoder è già iniettato nel controller (campo `encoder`), quindi la correzione è una singola riga.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:21` — Body ricevuto come Map<String, String> senza DTO, @Valid o Bean Validation
  - Fix: Creare un DTO `LoginRequest` con `@NotBlank` su entrambi i campi e usare `@Valid @RequestBody LoginRequest req` nel controller.
- **[MEDIUM]** `src/main/java/com/lipari/bank/web/AuthController.java:30` — Error response usa Map.of("error", ...) invece di ProblemDetail RFC 7807
  - Fix: Usare Spring Boot 3.x ProblemDetail built-in nella risposta 401, coerente con l'error handling del GlobalExceptionHandler.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:12` — Endpoint /api/auth/login senza versione nell'URI
  - Fix: Rinominare il base path a `/api/v1/auth` e documentare la policy di versioning.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:20` — Nessuna annotation @Operation/@ApiResponse su POST /api/auth/login
  - Fix: Aggiungere @Operation, @ApiResponse per 200 e 401, e @Schema sul DTO LoginRequest una volta creato.

---

## Riepilogo

- CRITICAL: 2
- HIGH: 1
- MEDIUM: 4
- LOW: 2
# Code Review Suite — Run `c5a1a825-7643-480c-bf58-c748ef3cd1e3`

**Durata**: 553.0s  **Token**: 4,285  **Costo**: $0.039

---


## code-reviewer-banking-domain
_Review di dominio banking_

Nessun finding.


## security-reviewer
_OWASP + Spring Security_

Nessun finding.


## performance-reviewer
_N+1, blocking I/O, pool tuning_

- **[HIGH]** `src/main/java/com/lipari/bank/movement/MovementService.java:35` — Le due findById() alle righe 35 e 37 non acquisiscono alcun lock sull'Account, e Account.java non dichiara un campo @Version: due transfer() concorrenti sullo stesso conto possono leggere il medesimo saldo prima che l'altra transazione committia, producendo un lost update nonostante @Transactional sia dichiarato.
  - Fix: Aggiungere @Lock(LockModeType.PESSIMISTIC_WRITE) ai metodi findById di AccountRepository (o creare un metodo findByIdForUpdate con quella annotazione) oppure aggiungere un campo @Version Long version su Account.java per usare l'ottimistic locking; in entrambi i casi i lock devono coprire entrambi gli account nello stesso ordine deterministico (per id crescente) per evitare deadlock.
- **[HIGH]** `src/main/java/com/lipari/bank/movement/MovementService.java:29` — Il metodo transfer() non accetta né controlla un header Idempotency-Key: un retry del client su timeout di rete o un retry automatico del gateway duplica il trasferimento addebitando due volte il conto sorgente.
  - Fix: Aggiungere un parametro String idempotencyKey al metodo transfer(), propagato dal MovementController dall'header HTTP 'Idempotency-Key'; come prima istruzione del metodo (prima di qualsiasi side-effect) verificare in una tabella processed_idempotency_keys (con colonne key, response_json, expires_at) se la chiave è già presente e, in caso affermativo, restituire la risposta precedentemente persistita; in caso contrario procedere con il transfer e salvare il risultato nella stessa tabella prima del commit.
- **[HIGH]** `src/main/java/com/lipari/bank/security/JwtService.java:23` — La costante SECRET è hardcoded come stringa letterale nel sorgente: chiunque legga il repository (sviluppatore interno, leak GitHub, dump dell'immagine container) può firmare token JWT validi e impersonare qualsiasi utente.
  - Fix: Rimuovere la costante e iniettare il valore tramite @Value("${jwt.secret}") su un campo String jwtSecret; in application.yml impostare jwt.secret: ${JWT_SECRET} (senza valore default) e fornire la variabile d'ambiente JWT_SECRET a runtime da K8s Secret, AWS Secrets Manager o HashiCorp Vault; non committare mai il valore reale in nessun file versionato.
- **[HIGH]** `src/main/resources/application.yml:7` — La password del datasource (liparipassword) è in chiaro nel file application.yml versionato nel repository, esponendo le credenziali del database a chiunque abbia accesso al codice sorgente.
  - Fix: Sostituire il valore letterale con spring.datasource.password: ${DB_PASSWORD} (senza default) e iniettare DB_PASSWORD a runtime dallo stesso secret manager usato per JWT_SECRET; verificare la git history per revocare/ruotare la password già esposta se il repository è mai stato accessibile a soggetti non autorizzati.
- **[MEDIUM]** `src/main/java/com/lipari/bank/movement/MovementService.java:14` — MovementService non dichiara alcun Logger né @Slf4j: un trasferimento completato con successo non produce nessuna riga di log con correlationId, fromAccountId, toAccountId e amount, rendendo impossibile ricostruire dai log applicativi chi ha spostato cosa in caso di contestazione cliente o indagine AML.
  - Fix: Aggiungere @Slf4j alla classe e inserire almeno un log.info() al termine della transazione riuscita con il pattern: log.info("transfer completed transferId={} from={} to={} amount={}", out.getId(), req.getFromAccountId(), req.getToAccountId(), req.getAmount()); il correlationId è già nel MDC e viene iniettato automaticamente dal pattern di logging configurato in application.yml.
- **[MEDIUM]** `src/main/java/com/lipari/bank/account/AccountController.java:33` — listAllWithMovements() chiama accountRepo.findAll() e poi, per ogni Account nello stream, movementRepo.findByAccountIdOrderByExecutedAtDesc(a.getId()): con N conti vengono eseguite N+1 query separate.
  - Fix: Creare una query JPQL dedicata nel MovementRepository o in AccountRepository con JOIN FETCH sui movimenti, oppure introdurre una relazione @OneToMany(fetch = FetchType.LAZY) su Account con un @EntityGraph(attributePaths = "movements") sul metodo del repository; in alternativa, spostare la logica in un AccountService che esegua una singola query proiettata su un DTO dedicato, evitando di esporre le entity JPA direttamente.
- **[MEDIUM]** `src/main/java/com/lipari/bank/account/AccountController.java:15` — AccountController inietta direttamente AccountRepository e MovementRepository (righe 15-16) e accede al database senza passare per alcun Service: la logica di business (composizione account+movimenti, future validazioni) risiede nel Controller, violando il pattern architetturale del progetto.
  - Fix: Introdurre un AccountService che incapsuli findById e listAllWithMovements; il Controller deve dipendere solo da AccountService, e il Service gestirà le dipendenze dai repository; questo centralizza anche la futura applicazione di @Transactional e della logica di autorizzazione per-account.
- **[MEDIUM]** `src/main/java/com/lipari/bank/account/AccountController.java:19` — AccountController espone direttamente l'entity JPA Account come corpo della risposta HTTP (ResponseEntity<Account>) e MovementController espone List<Movement>; le entity JPA devono rimanere interne al persistence layer, non essere serializzate direttamente come contratto API.
  - Fix: Definire DTO di risposta (es. AccountResponse, MovementResponse) distinti dalle entity JPA; usare MapStruct (già in scope architetturale del progetto) o conversione manuale nel Service per mappare Entity → DTO prima di restituirli al Controller; questo permette di modificare lo schema DB senza rompere il contratto API e di omettere campi interni.
- **[LOW]** `src/main/java/com/lipari/bank/web/AuthController.java:25` — jdbc.queryForObject() lancia EmptyResultDataAccessException quando lo username non esiste nel DB; questa eccezione non viene catturata localmente e il GlobalExceptionHandler la intercetta con handleGeneric(), restituendo HTTP 500 invece di 401, rivelando implicitamente che lo username non è registrato.
  - Fix: Sostituire queryForObject con query() o Optional-based query per gestire il caso 'utente non trovato' senza eccezione, oppure racchiudere la chiamata in un try-catch EmptyResultDataAccessException che restituisce 401 con lo stesso messaggio generico 'invalid credentials' usato per la password errata; spostare tutta la logica di autenticazione in un AuthService dedicato.

## rest-contract-reviewer
_DTO + status code + OpenAPI_

Nessun finding.


---

## Riepilogo

- CRITICAL: 0
- HIGH: 4
- MEDIUM: 4
- LOW: 1
---
name: compliance-aml-check
description: >
  Verifica compliance normativa AML (antiriciclaggio) di un diff/PR o di file di codice
  del LipariBank Spring che toccano movimento di denaro, screening PEP/watchlist, o
  segnalazioni UIF. Attivala automaticamente quando l'utente chiede una review o
  validazione di codice su questi temi, o cita esplicitamente AML / antiriciclaggio /
  compliance bancaria / SOS / PEP / watchlist. Non attivarla per domande generiche
  sull'AML o per scrivere codice ex novo senza una richiesta di verifica — in quel caso
  rispondi direttamente, poi eventualmente proponi di lanciare questa skill sul risultato.
  Copre gli obblighi normativi specifici (soglie di segnalazione, PEP, sanzioni, SOS a
  UIF); per problemi di qualità/sicurezza generici del codice bancario (transazionalità,
  idempotency tecnica su retry, N+1, JWT) preferisci invece il reviewer generalista di
  dominio banking — le due skill possono essere invocate insieme se la richiesta copre
  entrambi gli ambiti.
---

# Compliance AML Check — LipariBank

Skill **read-only**: analizza il diff o i file indicati e produce una tabella di findings. Non modifica codice.

Prima di segnalare l'assenza di un controllo (es. "nessuno screening PEP"), verifica
leggendo il contesto reale del metodo — non basarti solo su un match/non-match testuale
di un nome di metodo. Il controllo potrebbe esistere con un nome diverso, essere
delegato a una classe helper, o essere presente ma dentro codice commentato/di test.

## Output Format

Riporta i findings in questa tabella:

| Severity | File:Line | Anti-pattern | Riferimento normativo | Recommendation |
|----------|-----------|--------------|----------------------|----------------|

**Severity legend:**
- `CRITICAL` — segnalazione UIF mancante o bloccata
- `HIGH` — audit trail incompleto o controllo di sicurezza bypassabile
- `MEDIUM` — logging insufficiente o soglie non monitorate correttamente
- `LOW` — best practice non rispettata

Se non ci sono findings: **"Nessuna violazione AML rilevata."**

Nella colonna "Riferimento normativo", cita **esclusivamente** i riferimenti
esplicitamente indicati nei controlli di questo documento (es. Direttiva UE 2018/843
Art. 20, D.Lgs. 231/2007 Art. 35). Se il controllo violato non ha un riferimento
normativo scritto qui sotto, scrivi "policy interna LipariBank" — non inventare mai
articoli di legge, direttive o numeri di normativa che non compaiono in questo file.

Applica tutti e 5 i controlli a ciascun file toccato dal diff/PR, indipendentemente
dall'ordine — non sono sequenziali, ma verificali tutti prima di concludere.

---

## 1. Soglie Operative e Frazionamento

### Cosa verifica nel codice
Ogni operazione di trasferimento deve confrontare l'importo con le soglie AML obbligatorie:
- Movimento singolo **≥ 10.000 EUR** → obbligo di segnalazione cumulativa settimanale a Banca d'Italia
- Pattern di frazionamento: movimenti **≥ 5.000 EUR** ripetuti verso stesso beneficiario nello stesso giorno che sommano a soglia sospetta
- Il confronto deve usare `BigDecimal.compareTo()`, mai `double`/`float`
- La soglia deve essere una costante nominata, non un literal nel corpo del metodo

### Criterio di accettazione
Prima di ogni `debit()`/`credit()`/`save()` su un movimento:
1. L'importo è confrontato con `THRESHOLD_REPORTING` (10.000) e `THRESHOLD_FRAGMENTATION` (5.000)
2. Se superata, viene chiamato `amlService.flagForAmlReview(transactionId, reason)` o equivalente
3. La comparazione usa `BigDecimal.compareTo()`

### Esempio positivo
```java
private static final BigDecimal THRESHOLD_REPORTING    = new BigDecimal("10000.00");
private static final BigDecimal THRESHOLD_FRAGMENTATION = new BigDecimal("5000.00");

public void executeTransfer(TransferRequest req) {
    // ... logica trasferimento ...
    if (req.getAmount().compareTo(THRESHOLD_REPORTING) >= 0) {
        amlService.flagForAmlReview(req.getTransactionId(), "SOGLIA_10K");
    }
}
```

### Esempio negativo
```java
public void executeTransfer(TransferRequest req) {
    // nessun check soglia prima del movimento
    accountRepository.debit(req.getFromAccountId(), req.getAmount());
    accountRepository.credit(req.getToAccountId(), req.getAmount());
}
```

### Severity se violato
- Nessun check soglia → **HIGH** (se il flag non arriva a UIF → **CRITICAL**)
- `double`/`float` al posto di `BigDecimal` → **MEDIUM**
- Soglia hardcoded come literal nel corpo del metodo → **LOW**

---

## 2. PEP Screening (Politically Exposed Persons)

### Cosa verifica nel codice
Prima di eseguire un trasferimento o aprire un conto, il sistema deve effettuare lo screening PEP sul beneficiario/cliente. Il controllo deve essere:
- Esplicito: chiamata a un metodo di screening (`pepScreeningService.check(customerId)` o equivalente)
- Bloccante: se il cliente è PEP, il flusso non procede senza approvazione compliance manuale
- Loggato: il risultato (`PEP_POSITIVE` / `PEP_NEGATIVE`) deve apparire nel log strutturato

### Criterio di accettazione
Prima del `save()` / `debit()` / `credit()`:
1. Chiamata esplicita al servizio PEP
2. Risultato positivo → eccezione (`ComplianceHoldException`) o stato `PENDING_COMPLIANCE`
3. Esito loggato a livello `WARN` se PEP positivo, `DEBUG` se negativo

### Esempio positivo
```java
PepScreeningResult pep = pepScreeningService.check(req.getBeneficiaryId());
if (pep.isPositive()) {
    log.warn("PEP_POSITIVE beneficiary={} transactionId={}",
             req.getBeneficiaryId(), req.getTransactionId());
    throw new ComplianceHoldException("PEP screening: approvazione manuale richiesta");
}
```

### Esempio negativo
```java
// Nessuno screening PEP prima del salvataggio del movimento
movementRepository.save(movement);
```

### Severity se violato
- Screening PEP assente → **CRITICAL** (Direttiva UE 2018/843 Art. 20)
- Screening presente ma non bloccante (solo log, flusso prosegue) → **HIGH**
- Esito PEP non loggato → **MEDIUM**

---

## 3. Watchlist OFAC / EU Consolidated Sanctions

### Cosa verifica nel codice
Mittente **e** beneficiario devono essere controllati contro le liste sanzionate (OFAC e EU Consolidated Sanctions List) prima di ogni trasferimento. Il check deve:
- Coprire entrambe le parti della transazione
- Bloccare immediatamente l'operazione in caso di hit
- Non esporre il motivo del blocco al chiamante esterno (risposta HTTP generica)
- Persistere un record di audit con `watchlistHit=true` e lista di origine

### Criterio di accettazione
1. `sanctionsService.screen(fromId, toId)` chiamato su entrambe le parti
2. Hit → eccezione interna, risposta HTTP 422 con messaggio generico
3. Log interno: `SANCTIONS_HIT`, entità colpita, lista di origine (`OFAC` / `EU_SANCTIONS`)

### Esempio positivo
```java
SanctionsResult result = sanctionsService.screen(
    req.getFromAccountId(), req.getToAccountId());
if (result.isHit()) {
    auditLogger.log(AuditEvent.sanctionsHit(
        req.getTransactionId(), result.getMatchedList()));
    throw new SanctionsViolationException(); // messaggio generico verso client
}
```

### Esempio negativo
```java
// Solo beneficiario verificato, mittente ignorato; dettaglio esposto nel messaggio
if (sanctionsService.screen(req.getToAccountId()).isHit()) {
    throw new RuntimeException("Beneficiary blocked: " + req.getToAccountId());
}
```

### Severity se violato
- Nessuno screening watchlist → **CRITICAL**
- Screening solo su una delle due parti → **HIGH**
- Motivo del blocco esposto nel messaggio di errore esterno → **MEDIUM**
- Lista sanzionata non aggiornata (stale > 24h senza refresh job) → **HIGH**

---

## 4. Audit Trail — 4-Tupla Minima Obbligatoria

### Cosa verifica nel codice
Ogni evento finanziario (trasferimento, addebito, accredito, modifica saldo) deve produrre un record di audit persistito con la 4-tupla minima obbligatoria:
- `correlationId` — ID univoco della richiesta HTTP (da header `X-Correlation-ID`, propagato via MDC)
- `userId` — soggetto autenticato (da JWT claim `sub`, estratto da `SecurityContextHolder`)
- `ipAddress` — IP del chiamante (da `X-Forwarded-For` o `HttpServletRequest.getRemoteAddr()`)
- `executedAt` — timestamp UTC dell'esecuzione effettiva (non della ricezione), prodotto da `Clock` iniettato

Nessuno dei 4 campi può essere `null` o stringa vuota al momento del salvataggio.

### Criterio di accettazione
Il record di audit (entità JPA o log strutturato persistito) contiene tutti e 4 i campi valorizzati. Il test di unità deve verificare che nessuno sia null/blank.

### Esempio positivo
```java
AuditEntry entry = AuditEntry.builder()
    .correlationId(MDC.get("correlationId"))
    .userId(SecurityContextHolder.getContext().getAuthentication().getName())
    .ipAddress(request.getHeader("X-Forwarded-For"))
    .executedAt(Instant.now(clock))          // clock iniettato — testabile
    .eventType(AuditEventType.TRANSFER)
    .build();
auditRepository.save(entry);
```

### Esempio negativo
```java
// Log non strutturato, non persistito, ipAddress e executedAt assenti
log.info("Transfer executed by user={} correlationId={}", userId, correlationId);
```

### Severity se violato
- 1+ campi della 4-tupla assenti → **HIGH**
- Audit non persistito (solo log console/file, nessun repository) → **HIGH**
- `executedAt` basato su `System.currentTimeMillis()` invece di `Clock` iniettato → **MEDIUM**
- Campo presente ma costantemente `"unknown"` o `"N/A"` → **HIGH**

---

## 5. Segnalazione Operazione Sospetta (SOS) → UIF entro 24h

### Cosa verifica nel codice
Quando un'operazione viene flaggata come sospetta (da soglie, PEP, watchlist o euristiche), deve esistere un meccanismo che garantisce la segnalazione alla UIF (Unità di Informazione Finanziaria — Banca d'Italia) entro 24 ore dall'evento. Il check verifica:
- Presenza di un componente (`SosDispatcher`, job schedulato `@Scheduled`, o `ApplicationEvent`) che trasmette la segnalazione
- Il dispatch deve avere retry con chiave di idempotenza (nessun duplicato, nessuna perdita)
- Il record SOS deve contenere il `correlationId` dell'operazione originale per tracciabilità end-to-end

### Criterio di accettazione
Al momento del flag AML, esiste almeno uno tra:
1. Chiamata sincrona/asincrona a `sosService.submit(SosReport)` con `idempotencyKey = correlationId`
2. Job `@Scheduled` che processa la coda SOS con garantita esecuzione entro 24h
3. `ApplicationEvent` consumato da un `@EventListener` che notifica UIF

Il `SosReport` contiene: `correlationId`, `amount`, `currency`, `flagReason`, `flaggedAt`.

### Esempio positivo
```java
// Chiamata immediata con idempotenza garantita dal correlationId
SosReport report = SosReport.builder()
    .correlationId(correlationId)
    .amount(req.getAmount())
    .currency(req.getCurrency())
    .flagReason("SOGLIA_10K")
    .flaggedAt(Instant.now(clock))
    .build();
sosService.submit(report); // asincrono, retry 3x, idempotencyKey = correlationId
```

### Esempio negativo
```java
// Flag salvato nel DB ma nessuna trasmissione a UIF — violazione CRITICAL
amlFlagRepository.save(AmlFlag.of(transactionId, "SOGLIA_10K"));
// nessun SosDispatcher, nessun job, nessun ApplicationEvent
```

### Severity se violato
- Nessun meccanismo SOS → **CRITICAL** (D.Lgs. 231/2007 Art. 35: obbligo segnalazione entro 24h)
- SOS presente ma senza retry/idempotenza (rischio perdita o duplicazione) → **HIGH**
- `flaggedAt` assente o non correlato all'evento originale → **HIGH**
- Nessun log di conferma trasmissione / risposta UIF → **MEDIUM**

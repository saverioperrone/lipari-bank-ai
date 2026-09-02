# Policy AML interna — LipariBank

> ⚠️ **DOCUMENTO DEMO** — contenuto fittizio a scopo didattico (Bootcamp Claude Code).
> Non è una policy reale né consulenza normativa. Sostituire con il documento ufficiale.

**Versione:** corrente · **Ambito:** operazioni su conti e movimenti (`Account`, `Movement`)

## 1. Soglie di monitoraggio

| Regola | Soglia | Azione |
|--------|--------|--------|
| Operazione singola rilevante | ≥ 10.000 EUR | Flag `AML_REVIEW` prima del `save()` del movimento |
| Frazionamento (smurfing) | ≥ 5.000 EUR aggregati / 7 giorni | Flag `AML_REVIEW` + valutazione SOS |
| Operazioni circolari A→B→A | qualsiasi importo, entro 72h | Flag `AML_REVIEW` |

## 2. PEP screening

Prima di ogni trasferimento va verificato se il beneficiario è una Persona
Politicamente Esposta (rif. Direttiva UE 2018/843, Art. 20). Esito PEP positivo →
approvazione di secondo livello obbligatoria, operazione non auto-approvabile.

## 3. Sanzioni (OFAC / EU Consolidated List)

Mittente e beneficiario vanno entrambi confrontati con le liste sanzioni vigenti.
Match → blocco dell'operazione con messaggio generico all'utente (nessuna conferma
del motivo del blocco), notifica al team Compliance.

## 4. Audit trail

Ogni operazione rilevante deve persistere la 4-tupla:
`correlationId` + `userId` + `ipAddress` + `executedAt`.

## 5. Segnalazione Operazione Sospetta (SOS)

Operazioni flaggate e confermate sospette → SOS alla UIF entro 24h
(rif. D.Lgs. 231/2007, Art. 35), con invio idempotente e retry su fallimento.

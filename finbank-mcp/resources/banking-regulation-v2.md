# Regolamento operativo banking — LipariBank (estratto)

> ⚠️ **DOCUMENTO DEMO** — contenuto fittizio a scopo didattico (Bootcamp Claude Code).
> Non è un regolamento reale. Sostituire con il documento ufficiale.

**Versione:** 2 (2026) · **Ambito:** trasferimenti interni tra conti LipariBank

## A. Integrità del movimento

- Ogni trasferimento è atomico: debito e credito nella **stessa transazione**.
- Importi in `BigDecimal` (mai `double`/`float`), valuta esplicita (default EUR).
- Un movimento eseguito non è mutabile: correzioni solo via movimento di storno.

## B. Idempotenza

- I trasferimenti accettano un `Idempotency-Key` (UUID) lato client.
- Un retry con la stessa chiave non deve produrre un secondo addebito.

## C. Autorizzazione

- Il chiamante può operare solo su conti di cui è titolare (ownership check sul
  principal JWT vs `customer_id` del conto sorgente).
- Solo conti in stato `ACTIVE` possono essere addebitati o accreditati.

## D. Limiti operativi (demo)

| Parametro | Valore |
|-----------|--------|
| Importo minimo trasferimento | 0,01 EUR |
| Saldo non può diventare negativo | sì (rifiuto per fondi insufficienti) |
| Trasferimento verso lo stesso conto | vietato |

## E. Tracciabilità

Ogni operazione registra `correlationId` propagato in MDC per l'intera richiesta,
così log e audit sono correlabili end-to-end.

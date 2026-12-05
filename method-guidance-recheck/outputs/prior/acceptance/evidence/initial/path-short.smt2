; benchmark generated from python API
(set-info :status unknown)
(declare-fun argc () Int)
(declare-fun ledger_cents () Int)
(declare-fun settlement_cents () Int)
(assert
 (>= argc 0))
(assert
 (>= ledger_cents (- 99999999999999)))
(assert
 (<= ledger_cents 99999999999999))
(assert
 (>= settlement_cents (- 99999999999999)))
(assert
 (<= settlement_cents 99999999999999))
(assert
 (< argc 2))
(check-sat)

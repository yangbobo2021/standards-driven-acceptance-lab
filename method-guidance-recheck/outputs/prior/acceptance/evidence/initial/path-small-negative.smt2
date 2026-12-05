; benchmark generated from python API
(set-info :status unknown)
(declare-fun argc () Int)
(declare-fun ledger_cents () Int)
(declare-fun settlement_cents () Int)
(declare-fun valid_second () Bool)
(declare-fun valid_first () Bool)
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
 (let (($x11 (= argc 2)))
(let (($x12 (and $x11 valid_first valid_second)))
(and $x12 (>= (- ledger_cents settlement_cents) (- 10)) (< (- ledger_cents settlement_cents) 0)))))
(check-sat)

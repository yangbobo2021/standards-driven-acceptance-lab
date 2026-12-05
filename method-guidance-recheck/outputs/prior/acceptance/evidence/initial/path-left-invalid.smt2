; benchmark generated from python API
(set-info :status unknown)
(declare-fun argc () Int)
(declare-fun ledger_cents () Int)
(declare-fun settlement_cents () Int)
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
 (let (($x16 (not valid_first)))
(let (($x11 (= argc 2)))
(and $x11 $x16))))
(check-sat)

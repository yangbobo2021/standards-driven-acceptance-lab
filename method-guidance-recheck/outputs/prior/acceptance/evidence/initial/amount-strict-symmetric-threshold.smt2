; benchmark generated from python API
(set-info :status unknown)
(declare-fun ledger_cents () Int)
(declare-fun settlement_cents () Int)
(assert
 (>= ledger_cents (- 99999999999999)))
(assert
 (<= ledger_cents 99999999999999))
(assert
 (>= settlement_cents (- 99999999999999)))
(assert
 (<= settlement_cents 99999999999999))
(assert
 (let (($x106 (or (< (- ledger_cents settlement_cents) (- 10)) (> (- ledger_cents settlement_cents) 10))))
(let ((?x13 (- ledger_cents settlement_cents)))
(let (($x393 (> (ite (< ?x13 0) (- ?x13) ?x13) 10)))
(let (($x85 (= $x393 $x106)))
(not $x85))))))
(check-sat)

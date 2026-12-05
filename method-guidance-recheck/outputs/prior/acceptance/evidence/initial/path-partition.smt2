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
(let (($x34 (and $x12 (< (- ledger_cents settlement_cents) (- 10)))))
(let (($x32 (and $x12 (> (- ledger_cents settlement_cents) 10))))
(let (($x30 (and $x12 (>= (- ledger_cents settlement_cents) (- 10)) (< (- ledger_cents settlement_cents) 0))))
(let (($x26 (and $x12 (> (- ledger_cents settlement_cents) 0) (<= (- ledger_cents settlement_cents) 10))))
(let (($x22 (and $x12 (= (- ledger_cents settlement_cents) 0))))
(let (($x19 (and $x11 valid_first (not valid_second))))
(let ((?x481 (ite $x19 1 0)))
(let (($x17 (and $x11 (not valid_first))))
(let ((?x517 (ite $x17 1 0)))
(let ((?x449 (+ (ite (< argc 2) 1 0) (ite (> argc 2) 1 0) ?x517 ?x481 (ite $x22 1 0) (ite $x26 1 0) (ite $x30 1 0) (ite $x32 1 0) (ite $x34 1 0))))
(and (distinct ?x449 1) true))))))))))))))
(check-sat)

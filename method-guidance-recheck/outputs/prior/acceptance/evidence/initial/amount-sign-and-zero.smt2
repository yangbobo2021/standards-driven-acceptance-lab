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
 (let ((?x13 (- ledger_cents settlement_cents)))
(let ((?x361 (ite (= ?x13 0) 0 ?x13)))
(let (($x357 (< ?x361 0)))
(let ((?x315 (ite $x357 (- ?x361) ?x361)))
(let ((?x81 (mod ?x315 100)))
(let (($x389 (= ledger_cents settlement_cents)))
(let (($x74 (and (= $x357 (< ledger_cents settlement_cents)) (= (= ?x315 0) $x389) (=> $x389 (and (= (div ?x315 100) 0) (= ?x81 0))))))
(not $x74)))))))))
(check-sat)

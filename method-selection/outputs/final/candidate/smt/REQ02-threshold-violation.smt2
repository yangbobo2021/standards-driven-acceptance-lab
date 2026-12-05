; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let (($x50 (or (< (- ledger_cents clearing_cents) (- 10)) (> (- ledger_cents clearing_cents) 10))))
(let ((?x24 (- ledger_cents clearing_cents)))
(let (($x25 (< ?x24 0)))
(let ((?x30 (ite $x25 (- ?x24) ?x24)))
(let (($x45 (or (< 10 ?x30))))
(xor $x45 $x50)))))))
(check-sat)

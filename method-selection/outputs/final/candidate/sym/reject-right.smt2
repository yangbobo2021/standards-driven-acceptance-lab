; benchmark generated from python API
(set-info :status unknown)
(declare-fun argc () Int)
(declare-fun left () String)
(declare-fun right () String)
(assert
 (= argc 2))
(assert
 (= left "0.00"))
(assert
 (let ((?x34 (re.++ (re.opt (str.to_re "-")) ((_ re.loop 1 12) (re.range "0" "9")))))
 (let ((?x36 (re.++ (re.++ ?x34 (str.to_re ".")) ((_ re.loop 2 2) (re.range "0" "9")))))
 (str.in_re left ?x36))))
(assert
 (let ((?x34 (re.++ (re.opt (str.to_re "-")) ((_ re.loop 1 12) (re.range "0" "9")))))
 (let ((?x36 (re.++ (re.++ ?x34 (str.to_re ".")) ((_ re.loop 2 2) (re.range "0" "9")))))
 (let (($x41 (str.in_re right ?x36)))
 (not $x41)))))
(assert
 (not (str.contains left "\u{0}")))
(assert
 (not (str.contains right "\u{0}")))
(check-sat)

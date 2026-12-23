.PROGRAM varini() #3; #2; #0; #8; #6; #0
;
; Ejemplo de declaración de E/S Kawasaki para el proyecto demo
; (en un backup real, varini puede convivir con el resto de programas del .as)
;
  i_robot_ready = 4        ; Robot ready -> PLC
  i_robot_cycle_done = 5   ; Cycle done robot -> PLC
  i_robot_error = 6        ; Robot error -> PLC
  o_robot_enable = 1       ; Robot enable PLC -> robot
  o_robot_start = 2        ; Cycle start PLC -> robot
  o_robot_reset = 3        ; Reset PLC -> robot
.END

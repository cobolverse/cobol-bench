      *> MATRIX: multiply two 120 x 120 signed matrices. They are
      *> flat OCCURS tables indexed by (row - 1) * N + col, the way
      *> it is done when a compiler has no nested OCCURS: not every
      *> compiler under test has them yet. The inner loop is pure
      *> subscript arithmetic and multiply-add.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MATRIX.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N          PIC 9(4)   VALUE 120.
       01 I          PIC 9(4)   VALUE 0.
       01 J          PIC 9(4)   VALUE 0.
       01 K          PIC 9(4)   VALUE 0.
       01 X          PIC 9(9)   VALUE 777.
       01 M          PIC 9(9)   VALUE 1999.
       01 S          PIC S9(12) VALUE 0.
       01 TRACE-V    PIC S9(15) VALUE 0.
       01 TOTAL      PIC S9(15) VALUE 0.
       01 IA         PIC 9(9)   VALUE 0.
       01 IB         PIC 9(9)   VALUE 0.
       01 ROW0       PIC 9(9)   VALUE 0.
       01 MAT-A.
          05 A       PIC S9(6)  OCCURS 14400 TIMES.
       01 MAT-B.
          05 B       PIC S9(6)  OCCURS 14400 TIMES.
       01 MAT-C.
          05 C       PIC S9(12) OCCURS 14400 TIMES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.n " N
           DISPLAY "OTEL SPAN-BEGIN matrix.fill"
           MOVE 0 TO I
           PERFORM UNTIL I >= N
               ADD 1 TO I
               MOVE 0 TO J
               PERFORM UNTIL J >= N
                   ADD 1 TO J
                   COMPUTE X = X * 3 + 1
                   PERFORM UNTIL X < M
                       SUBTRACT M FROM X
                   END-PERFORM
                   COMPUTE IA = (I - 1) * N + J
                   COMPUTE A(IA) = X - 1000
                   COMPUTE X = X * 3 + 1
                   PERFORM UNTIL X < M
                       SUBTRACT M FROM X
                   END-PERFORM
                   COMPUTE B(IA) = 999 - X
               END-PERFORM
           END-PERFORM
           DISPLAY "OTEL SPAN-END matrix.fill"
           DISPLAY "OTEL SPAN-BEGIN matrix.multiply"
           MOVE 0 TO I
           PERFORM UNTIL I >= N
               ADD 1 TO I
               COMPUTE ROW0 = (I - 1) * N
               MOVE 0 TO J
               PERFORM UNTIL J >= N
                   ADD 1 TO J
                   MOVE 0 TO S
                   MOVE ROW0 TO IA
                   MOVE J TO IB
                   MOVE 0 TO K
                   PERFORM UNTIL K >= N
                       ADD 1 TO K
                       ADD 1 TO IA
                       COMPUTE S = S + A(IA) * B(IB)
                       ADD N TO IB
                   END-PERFORM
                   COMPUTE IA = ROW0 + J
                   MOVE S TO C(IA)
               END-PERFORM
           END-PERFORM
           DISPLAY "OTEL SPAN-END matrix.multiply"
           DISPLAY "OTEL SPAN-BEGIN matrix.reduce"
           MOVE 0 TO I
           PERFORM UNTIL I >= N
               ADD 1 TO I
               COMPUTE IA = (I - 1) * N + I
               COMPUTE TRACE-V = TRACE-V + C(IA)
               MOVE 0 TO J
               PERFORM UNTIL J >= N
                   ADD 1 TO J
                   COMPUTE IA = (I - 1) * N + J
                   COMPUTE TOTAL = TOTAL + C(IA)
               END-PERFORM
           END-PERFORM
           DISPLAY "OTEL SPAN-END matrix.reduce"
           DISPLAY "TRACE " TRACE-V
           DISPLAY "TOTAL " TOTAL
           DISPLAY "C(1,1) " C(1)
           DISPLAY "C(N,N) " C(14400)
           STOP RUN.

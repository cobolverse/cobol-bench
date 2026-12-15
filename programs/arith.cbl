      *> ARITH: integer arithmetic on zoned decimal (USAGE DISPLAY).
      *> Every digit is a byte, so every ADD is a little string
      *> parade. This is the COBOL default and the baseline for
      *> everything else in the suite.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ARITH.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N          PIC 9(9)  VALUE 3000000.
       01 I          PIC 9(9)  VALUE 0.
       01 X          PIC 9(9)  VALUE 12345.
       01 M          PIC 9(9)  VALUE 1000003.
       01 ACC        PIC 9(15) VALUE 0.
       01 HI         PIC 9(9)  VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.iterations " N
           DISPLAY "OTEL SPAN-BEGIN arith.loop"
           PERFORM UNTIL I >= N
               ADD 1 TO I
      *> x := (7x + 3) mod m, with the mod done by subtraction:
      *> division is where compilers disagree, and this benchmark
      *> is about addition.
               COMPUTE X = X * 7 + 3
               PERFORM UNTIL X < M
                   SUBTRACT M FROM X
               END-PERFORM
               ADD X TO ACC
               IF X > HI
                   MOVE X TO HI
               END-IF
           END-PERFORM
           DISPLAY "OTEL SPAN-END arith.loop"
           DISPLAY "ACC " ACC
           DISPLAY "HI " HI
           DISPLAY "X " X
           STOP RUN.

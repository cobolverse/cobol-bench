       IDENTIFICATION DIVISION.
       PROGRAM-ID. FBDIV.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A        PIC 9(9) VALUE 7.
       01 Q        PIC 9(9) VALUE 0.
       01 R        PIC 9(9) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           COMPUTE Q = A / 2
           COMPUTE R = A - Q * 2
           DISPLAY "Q " Q " R " R
           COMPUTE R = A - (A / 2) * 2
           DISPLAY "R2 " R
           STOP RUN.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. FBDIV2.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A        PIC 9(3)V99 VALUE 2.00.
       01 D        PIC 9(3)V99 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           COMPUTE D = A / 3 + 0.005
           DISPLAY "D " D
           STOP RUN.

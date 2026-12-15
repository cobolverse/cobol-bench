       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRNUM.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N        PIC 9(6) VALUE 21208.
       01 OUT-S    PIC X(20) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           STRING "ACCT" DELIMITED BY SIZE
                  N DELIMITED BY SIZE
                  INTO OUT-S
           DISPLAY "[" OUT-S "]"
           STOP RUN.

-- gitjobs schema 10: hours rows record the person the time is for.

IF COL_LENGTH(N'gitjobs.Hours', N'Username') IS NULL
    ALTER TABLE gitjobs.Hours ADD Username NVARCHAR(64) NULL;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 10)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (10, SYSUTCDATETIME());

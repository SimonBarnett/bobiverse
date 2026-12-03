-- gitjobs schema 16: keep a truncated failure log on gitjobs.Ci.

IF COL_LENGTH(N'gitjobs.Ci', N'FailLog') IS NULL
    ALTER TABLE gitjobs.Ci ADD FailLog NVARCHAR(MAX) NULL;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 16)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (16, SYSUTCDATETIME());

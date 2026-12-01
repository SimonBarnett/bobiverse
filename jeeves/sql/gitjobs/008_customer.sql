-- gitjobs schema 8: priority customer catalog. Repos link to gitjobs.Repo.

IF OBJECT_ID(N'gitjobs.Customer', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Customer (
        CustomerId INT IDENTITY(1, 1) NOT NULL
            CONSTRAINT PK_gitjobs_Customer PRIMARY KEY,
        Name NVARCHAR(120) NOT NULL,
        Path NVARCHAR(240) NOT NULL,
        CONSTRAINT UQ_gitjobs_Customer_Name UNIQUE (Name)
    );
END;

IF OBJECT_ID(N'gitjobs.CustomerTask', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.CustomerTask (
        CustomerId INT NOT NULL,
        Kind NVARCHAR(8) NOT NULL,
        Title NVARCHAR(240) NOT NULL,
        Path NVARCHAR(400) NOT NULL,
        CONSTRAINT PK_gitjobs_CustomerTask PRIMARY KEY (CustomerId, Kind, Path),
        CONSTRAINT FK_gitjobs_CustomerTask_Customer
            FOREIGN KEY (CustomerId) REFERENCES gitjobs.Customer (CustomerId)
    );
END;

IF OBJECT_ID(N'gitjobs.CustomerRepo', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.CustomerRepo (
        CustomerId INT NOT NULL,
        RepoId INT NOT NULL,
        CONSTRAINT PK_gitjobs_CustomerRepo PRIMARY KEY (CustomerId, RepoId),
        CONSTRAINT FK_gitjobs_CustomerRepo_Customer
            FOREIGN KEY (CustomerId) REFERENCES gitjobs.Customer (CustomerId),
        CONSTRAINT FK_gitjobs_CustomerRepo_Repo
            FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId)
    );
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 8)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (8, SYSUTCDATETIME());

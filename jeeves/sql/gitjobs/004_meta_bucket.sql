-- Allow bucket meta for focus/ignore rows that are not offerable jobs.
SET NOCOUNT ON;
GO

IF EXISTS (
    SELECT 1 FROM sys.check_constraints
    WHERE name = N'CK_gitjobs_Job_Bucket'
      AND parent_object_id = OBJECT_ID(N'gitjobs.Job')
)
    ALTER TABLE gitjobs.Job DROP CONSTRAINT CK_gitjobs_Job_Bucket;
GO

ALTER TABLE gitjobs.Job WITH CHECK ADD CONSTRAINT CK_gitjobs_Job_Bucket CHECK (
    Bucket IN (N'unaccepted', N'accepted', N'done', N'meta')
);
GO

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 4)
    INSERT INTO gitjobs.SchemaVersion (Version) VALUES (4);
GO

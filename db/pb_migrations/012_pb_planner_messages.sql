-- Migration 012: Student <-> Administration messaging thread with timestamps & attachments.
CREATE TABLE IF NOT EXISTS pb_planner_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
  sender_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
  sender_name text NOT NULL,
  sender_role text NOT NULL CHECK (sender_role IN ('student', 'admin', 'counsellor')),
  body text NOT NULL DEFAULT '',
  attachments jsonb NOT NULL DEFAULT '[]'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS pb_idx_planner_messages_student_created
  ON pb_planner_messages (student_id, created_at ASC);

ALTER TABLE pb_planner_messages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS pb_planner_messages_select ON pb_planner_messages;
CREATE POLICY pb_planner_messages_select ON pb_planner_messages
  FOR SELECT USING (
    student_id = auth.uid()
    OR EXISTS (SELECT 1 FROM pb_users u WHERE u.id = auth.uid() AND u.role = 'admin')
    OR EXISTS (
      SELECT 1 FROM pb_counsellor_students cs
      WHERE cs.counsellor_id = auth.uid() AND cs.student_id = pb_planner_messages.student_id
    )
  );

DROP POLICY IF EXISTS pb_planner_messages_insert ON pb_planner_messages;
CREATE POLICY pb_planner_messages_insert ON pb_planner_messages
  FOR INSERT WITH CHECK (
    sender_id = auth.uid()
    AND (
      student_id = auth.uid()
      OR EXISTS (SELECT 1 FROM pb_users u WHERE u.id = auth.uid() AND u.role = 'admin')
      OR EXISTS (
        SELECT 1 FROM pb_counsellor_students cs
        WHERE cs.counsellor_id = auth.uid() AND cs.student_id = pb_planner_messages.student_id
      )
    )
  );

GRANT SELECT, INSERT ON pb_planner_messages TO authenticated;

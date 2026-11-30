import { Alert, Code, Text } from "@mantine/core";
import { IconCircleCheck } from "@tabler/icons-react";
import type { ReactNode } from "react";

import type { SaveView } from "../../api/types";

// What a save wrote, and where the previous version is kept.
export function SavedAlert({ saved, children }: { saved: SaveView; children?: ReactNode }) {
  return (
    <Alert color="green" icon={<IconCircleCheck />} title="Saved, and the check passes">
      <Text size="sm">
        Wrote <Code>{saved.path}</Code>.
      </Text>
      {saved.backup && (
        <Text size="sm">
          The previous version is kept in <Code>{saved.backup}</Code>.
        </Text>
      )}
      {children}
    </Alert>
  );
}

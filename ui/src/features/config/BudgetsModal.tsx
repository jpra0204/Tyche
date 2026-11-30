// Which strategies run, and with what share of the account (ADR-0047, E3). The table
// becomes exactly what is ticked here: a strategy left unticked stops running, and its
// file stays. Budgets are fractions of equity; whatever is left over is cash.
import {
  Alert,
  Button,
  Checkbox,
  Group,
  Modal,
  Stack,
  Table,
  Text,
  TextInput,
} from "@mantine/core";
import { useState } from "react";

import type { SaveView, StrategyDetailView } from "../../api/types";
import { ErrorAlert } from "../../components/ErrorAlert";
import { percent } from "../../lib/format";
import { useCurrentRun } from "../runs/useRun";
import { SavedAlert } from "./SavedAlert";
import { useSaveBudgets } from "./useConfig";

const BUDGET = /^(0\.[0-9]{1,6}|1(\.0{1,6})?)$/;

// Sum of decimal strings in millionths, so 0.1 + 0.2 is exactly 0.3.
function total(values: string[]): number {
  return values.reduce((sum, v) => sum + Math.round(Number(v) * 1_000_000), 0) / 1_000_000;
}

export function BudgetsModal({
  strategies,
  onClose,
  paperStarted,
}: {
  strategies: StrategyDetailView[];
  onClose: () => void;
  paperStarted: boolean;
}) {
  const save = useSaveBudgets();
  const running = useCurrentRun().data?.state === "running";
  const [rows, setRows] = useState(() =>
    strategies.map((s) => ({ id: s.strategy_id, runs: s.budget != null, budget: s.budget ?? "" })),
  );
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState<SaveView | null>(null);

  const chosen = rows.filter((r) => r.runs);
  const wellFormed = chosen.every((r) => BUDGET.test(r.budget));
  const sum = wellFormed ? total(chosen.map((r) => r.budget)) : NaN;
  const ready =
    chosen.length > 0 && wellFormed && sum <= 1 && (!paperStarted || confirmed) && !running;

  function update(id: string, change: Partial<{ runs: boolean; budget: string }>) {
    setRows((all) => all.map((r) => (r.id === id ? { ...r, ...change } : r)));
  }

  function submit() {
    const budgets = Object.fromEntries(chosen.map((r) => [r.id, r.budget]));
    save.mutate({ budgets, paper_confirmed: confirmed }, { onSuccess: setSaved });
  }

  return (
    <Modal opened onClose={onClose} title="Budgets: which strategies run" size="lg">
      {saved ? (
        <Stack gap="sm">
          <SavedAlert saved={saved} />
          <Group justify="flex-end">
            <Button onClick={onClose}>Done</Button>
          </Group>
        </Stack>
      ) : (
        <Stack gap="sm">
          <Text size="xs" c="dimmed">
            Each budget is a fraction of the account (0.5 is 50%), above 0 and at most 1;
            together at most 1. What is left is cash. An unticked strategy stops running; its
            file stays.
          </Text>
          <Table fz="sm" verticalSpacing={6}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Runs</Table.Th>
                <Table.Th>Strategy</Table.Th>
                <Table.Th>Budget</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r) => (
                <Table.Tr key={r.id}>
                  <Table.Td>
                    <Checkbox
                      checked={r.runs}
                      onChange={(event) => update(r.id, { runs: event.currentTarget.checked })}
                      aria-label={`${r.id} runs`}
                    />
                  </Table.Td>
                  <Table.Td>{r.id}</Table.Td>
                  <Table.Td>
                    <TextInput
                      value={r.budget}
                      onChange={(event) => update(r.id, { budget: event.currentTarget.value.trim() })}
                      disabled={!r.runs}
                      placeholder="e.g. 0.5"
                      error={r.runs && r.budget !== "" && !BUDGET.test(r.budget) ? "above 0, at most 1" : undefined}
                      rightSection={
                        r.runs && BUDGET.test(r.budget) ? (
                          <Text size="xs" c="dimmed">
                            {percent(r.budget)}
                          </Text>
                        ) : null
                      }
                      rightSectionWidth={56}
                      w={160}
                    />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Group gap="lg">
            <Text size="sm">
              Total: <b>{Number.isNaN(sum) ? "–" : percent(String(sum))}</b>
            </Text>
            <Text size="sm" c="dimmed">
              Cash: {Number.isNaN(sum) || sum > 1 ? "–" : percent(String(1 - sum))}
            </Text>
          </Group>
          {sum > 1 && <Text size="sm" c="red">Together the budgets are more than 100%.</Text>}
          {chosen.length === 0 && <Text size="sm" c="red">At least one strategy must run.</Text>}
          {paperStarted && (
            <Alert color="orange" title="Paper trading has started">
              <Text size="sm">The next paper run trades with these budgets.</Text>
              <Checkbox
                mt="xs"
                label="I know the next paper run uses this"
                checked={confirmed}
                onChange={(event) => setConfirmed(event.currentTarget.checked)}
              />
            </Alert>
          )}
          {running && (
            <Text size="sm" c="dimmed">
              A run is going; save when it ends.
            </Text>
          )}
          {save.isError && <ErrorAlert error={save.error} title="Not saved" />}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button disabled={!ready} loading={save.isPending} onClick={submit}>
              Save
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

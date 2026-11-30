// Edit a risk profile, or create one from a copy (ADR-0047). The values are fractions,
// as the file holds them; each field shows the percent and its guardrail. Nothing is
// written unless the whole configuration passes its check with the change.
import {
  Alert,
  Button,
  Checkbox,
  Code,
  Group,
  Modal,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { IconCircleCheck } from "@tabler/icons-react";
import { useState } from "react";

import type { GuardrailsView, RiskProfileView, SaveView } from "../../api/types";
import { ErrorAlert } from "../../components/ErrorAlert";
import { percent } from "../../lib/format";
import { useCurrentRun } from "../runs/useRun";
import { useSaveRiskProfile } from "./useConfig";

type FractionKey = "risk_per_trade" | "max_position_size" | "daily_loss_limit" | "drawdown_kill";

const FRACTIONS: { key: FractionKey; label: string; ceiling: (g: GuardrailsView) => string; help: string }[] = [
  { key: "risk_per_trade", label: "Risk per trade", ceiling: (g) => g.max_risk_per_trade, help: "What one trade may lose at its stop" },
  { key: "max_position_size", label: "Position size", ceiling: (g) => g.max_position_size, help: "The most one position may be" },
  { key: "daily_loss_limit", label: "Daily loss limit", ceiling: (g) => g.max_daily_loss_limit, help: "A day's loss that blocks new entries" },
  { key: "drawdown_kill", label: "Drawdown kill", ceiling: (g) => g.max_drawdown_kill, help: "A fall from the peak that halts trading" },
];

const FRACTION = /^(0(\.[0-9]{1,6})?|1(\.0{1,6})?)$/;

export interface ProfileTarget {
  // The profile to edit, or null to create a new one.
  name: string | null;
  start: RiskProfileView;
}

export function ProfileModal({
  target,
  onClose,
  guardrails,
  profiles,
  paperStarted,
}: {
  target: ProfileTarget;
  onClose: () => void;
  guardrails: GuardrailsView;
  profiles: string[];
  paperStarted: boolean;
}) {
  const save = useSaveRiskProfile();
  const running = useCurrentRun().data?.state === "running";
  const creating = target.name === null;
  const [name, setName] = useState("");
  const [copyFrom, setCopyFrom] = useState(target.start.name);
  const [values, setValues] = useState<Record<FractionKey, string>>({
    risk_per_trade: target.start.risk_per_trade,
    max_position_size: target.start.max_position_size,
    daily_loss_limit: target.start.daily_loss_limit,
    drawdown_kill: target.start.drawdown_kill,
  });
  const [positions, setPositions] = useState<number | string>(target.start.max_open_positions);
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState<SaveView | null>(null);

  const wellFormed = FRACTIONS.every((f) => FRACTION.test(values[f.key])) && positions !== "";
  const ready = wellFormed && (!creating || name !== "") && (!paperStarted || confirmed) && !running;

  function submit() {
    const form = { ...values, max_open_positions: Number(positions), paper_confirmed: confirmed };
    save.mutate(
      { name: target.name, form: creating ? { ...form, name, copy_from: copyFrom } : form },
      { onSuccess: setSaved },
    );
  }

  const title = creating ? "New risk profile" : `Edit risk profile ${target.name}`;

  return (
    <Modal opened onClose={onClose} title={title} size="lg">
      {saved ? (
        <Stack gap="sm">
          <Alert color="green" icon={<IconCircleCheck />} title="Saved, and the check passes">
            <Text size="sm">
              Wrote <Code>{saved.path}</Code>.
            </Text>
            {saved.backup && (
              <Text size="sm">
                The previous version is kept in <Code>{saved.backup}</Code>.
              </Text>
            )}
          </Alert>
          <Group justify="flex-end">
            <Button onClick={onClose}>Done</Button>
          </Group>
        </Stack>
      ) : (
        <Stack gap="sm">
          {creating && (
            <Group grow align="flex-start">
              <TextInput
                label="Name"
                description="Lower case: a letter first, then letters, digits, - or _"
                placeholder="e.g. careful"
                value={name}
                onChange={(event) => setName(event.currentTarget.value.trim())}
                required
                data-autofocus
              />
              <Select
                label="Copy from"
                description="Its comments come with it"
                data={profiles}
                value={copyFrom}
                onChange={(value) => value && setCopyFrom(value)}
                allowDeselect={false}
              />
            </Group>
          )}
          <Text size="xs" c="dimmed">
            Fractions of the account: 0.01 is 1%. Each must stay at or under its guardrail.
          </Text>
          <SimpleGrid cols={2}>
            {FRACTIONS.map((f) => {
              const value = values[f.key];
              const ok = FRACTION.test(value);
              return (
                <TextInput
                  key={f.key}
                  label={f.label}
                  description={`${f.help}. Guardrail ${percent(f.ceiling(guardrails))}`}
                  value={value}
                  onChange={(event) => {
                    const next = event.currentTarget.value.trim();
                    setValues((v) => ({ ...v, [f.key]: next }));
                  }}
                  error={ok ? undefined : "a fraction from 0 to 1, e.g. 0.015"}
                  rightSection={ok ? <Text size="xs" c="dimmed">{percent(value)}</Text> : null}
                  rightSectionWidth={60}
                />
              );
            })}
            <NumberInput
              label="Open positions"
              description={`The most held at once. Guardrail ${guardrails.max_open_positions}`}
              value={positions}
              onChange={setPositions}
              min={1}
              max={100}
              allowDecimal={false}
            />
          </SimpleGrid>
          {paperStarted && (
            <Alert color="orange" title="Paper trading has started">
              <Text size="sm">
                The next paper run trades with whatever is saved. Experiments are safer in a
                sandbox workspace.
              </Text>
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
          <Text size="xs" c="dimmed">
            Nothing is written unless the whole configuration passes its check with this
            change. The file's comments are kept, and its previous version is saved in
            <Code>config/.history/</Code>.
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button disabled={!ready} loading={save.isPending} onClick={submit}>
              {creating ? "Create" : "Save"}
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

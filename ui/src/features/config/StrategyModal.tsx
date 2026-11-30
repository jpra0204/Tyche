// Edit a strategy's parameters, or create a strategy from a plugin (ADR-0047, E2).
// The fields are drawn from the plugin's own parameter model (GET /api/plugins), so a
// new plugin or parameter appears here with no change to this file. Nothing is written
// unless the whole configuration passes its check, this strategy built included.
import {
  Alert,
  Button,
  Checkbox,
  Code,
  Group,
  Modal,
  MultiSelect,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { IconCircleCheck } from "@tabler/icons-react";
import { useState } from "react";

import type {
  CandidateView,
  InstrumentRef,
  ParameterFieldView,
  PluginsView,
  SaveView,
  StrategyForm,
} from "../../api/types";
import { ErrorAlert } from "../../components/ErrorAlert";
import { useCurrentRun } from "../runs/useRun";
import { useSaveStrategy } from "./useConfig";

// buy_and_hold names one instrument as three flat parameters; the form shows one choice.
const SINGLE = ["symbol", "exchange", "asset_class"];

const DECIMAL = /^[0-9]{1,9}(\.[0-9]{1,6})?$/;

type Values = Record<string, unknown>;

export interface StrategyTarget {
  // The strategy to edit, or null to create one.
  name: string | null;
  plugin: string;
  parameters: Values;
}

function label(field: string): string {
  const text = field.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function bounds(field: ParameterFieldView): string {
  const parts = [];
  if (field.ge != null) parts.push(`at least ${field.ge}`);
  if (field.gt != null) parts.push(`above ${field.gt}`);
  if (field.lt != null) parts.push(`below ${field.lt}`);
  if (field.min_items != null) parts.push(`at least ${field.min_items}`);
  const rule = parts.join(", ");
  const fallback = field.required ? "Required" : `Default ${String(field.default)}`;
  return rule ? `${fallback}; ${rule}` : fallback;
}

function labelOf(ref: Partial<InstrumentRef>): string {
  return `${ref.symbol ?? ""}@${ref.exchange ?? ""}`;
}

function refOf(candidates: CandidateView[], text: string): InstrumentRef | null {
  const found = candidates.find((c) => c.label === text);
  if (!found) return null;
  return {
    symbol: found.symbol,
    exchange: found.exchange,
    asset_class: found.asset_class as InstrumentRef["asset_class"],
  };
}

function startValues(fields: ParameterFieldView[], given: Values): Values {
  const values: Values = {};
  for (const field of fields) {
    values[field.name] = given[field.name] ?? field.default ?? (field.kind === "instruments" ? [] : "");
  }
  return values;
}

function Field({
  field,
  value,
  onChange,
  candidates,
}: {
  field: ParameterFieldView;
  value: unknown;
  onChange: (value: unknown) => void;
  candidates: CandidateView[];
}) {
  const description = bounds(field);
  switch (field.kind) {
    case "int":
      return (
        <NumberInput
          label={label(field.name)}
          description={description}
          value={value as number | string}
          onChange={onChange}
          min={field.ge != null ? Number(field.ge) : undefined}
          allowDecimal={false}
        />
      );
    case "decimal": {
      const text = String(value ?? "");
      return (
        <TextInput
          label={label(field.name)}
          description={description}
          value={text}
          onChange={(event) => onChange(event.currentTarget.value.trim())}
          error={text === "" || DECIMAL.test(text) ? undefined : "a number, e.g. 2.5"}
        />
      );
    }
    case "choice":
      return (
        <Select
          label={label(field.name)}
          description={description}
          data={field.choices}
          value={String(value ?? "")}
          onChange={onChange}
          allowDeselect={false}
        />
      );
    case "instruments": {
      const refs = (value as InstrumentRef[] | undefined) ?? [];
      return (
        <MultiSelect
          label={label(field.name)}
          description={`${description}. Only the market profile's candidates`}
          data={candidates.map((c) => c.label)}
          value={refs.map(labelOf)}
          onChange={(labels) =>
            onChange(labels.map((l) => refOf(candidates, l)).filter((r) => r !== null))
          }
          searchable
        />
      );
    }
    default:
      return (
        <TextInput
          label={label(field.name)}
          description={description}
          value={String(value ?? "")}
          onChange={(event) => onChange(event.currentTarget.value.trim())}
        />
      );
  }
}

export function StrategyModal({
  target,
  onClose,
  plugins,
  paperStarted,
}: {
  target: StrategyTarget;
  onClose: () => void;
  plugins: PluginsView;
  paperStarted: boolean;
}) {
  const save = useSaveStrategy();
  const running = useCurrentRun().data?.state === "running";
  const creating = target.name === null;
  const [name, setName] = useState("");
  const [plugin, setPlugin] = useState(target.plugin);
  const fields = plugins.plugins.find((p) => p.name === plugin)?.fields ?? [];
  const [values, setValues] = useState<Values>(() => startValues(fields, target.parameters));
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState<SaveView | null>(null);

  const single = SINGLE.every((key) => fields.some((f) => f.name === key));
  const shown = single ? fields.filter((f) => !SINGLE.includes(f.name)) : fields;

  function choosePlugin(next: string) {
    setPlugin(next);
    const nextFields = plugins.plugins.find((p) => p.name === next)?.fields ?? [];
    setValues(startValues(nextFields, {}));
  }

  function parameters(): Values {
    const out: Values = {};
    for (const field of fields) {
      const value = values[field.name];
      if (value === "" || value === null || value === undefined) continue;
      out[field.name] = field.kind === "int" ? Number(value) : value;
    }
    return out;
  }

  const ready =
    (!creating || name !== "") && (!paperStarted || confirmed) && !running && fields.length > 0;

  function submit() {
    const form = {
      parameters: parameters() as StrategyForm["parameters"],
      paper_confirmed: confirmed,
    };
    save.mutate(
      { name: target.name, form: creating ? { ...form, name, plugin } : form },
      { onSuccess: setSaved },
    );
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={creating ? "New strategy" : `Edit strategy ${target.name}`}
      size="lg"
    >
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
            {creating && (
              <Text size="sm" mt="xs">
                It runs only with a budget: add <Code>{name} = "…"</Code> under{" "}
                <Code>[strategies]</Code> in <Code>config/tyche.toml</Code>.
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
                placeholder="e.g. rotation_two"
                value={name}
                onChange={(event) => setName(event.currentTarget.value.trim())}
                required
                data-autofocus
              />
              <Select
                label="Plugin"
                description="The strategy's logic"
                data={plugins.plugins.map((p) => p.name)}
                value={plugin}
                onChange={(value) => value && choosePlugin(value)}
                allowDeselect={false}
              />
            </Group>
          )}
          {single && (
            <Select
              label="Instrument"
              description="One of the market profile's candidates"
              data={plugins.candidates.map((c) => c.label)}
              value={labelOf(values as Partial<InstrumentRef>)}
              onChange={(text) => {
                const ref = text ? refOf(plugins.candidates, text) : null;
                if (ref) setValues((v) => ({ ...v, ...ref }));
              }}
              allowDeselect={false}
              searchable
            />
          )}
          <SimpleGrid cols={2}>
            {shown.map((field) => (
              <Field
                key={field.name}
                field={field}
                value={values[field.name]}
                onChange={(value) => setValues((v) => ({ ...v, [field.name]: value }))}
                candidates={plugins.candidates}
              />
            ))}
          </SimpleGrid>
          {paperStarted && (
            <Alert color="orange" title="Paper trading has started">
              <Text size="sm">
                If this strategy has a budget, the next paper run trades with whatever is
                saved. Experiments are safer in a sandbox workspace.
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
            Only <Code>[parameters]</Code> changes. Nothing is written unless the whole
            configuration passes its check and this strategy builds. Changing parameters
            after seeing a backtest, then testing again, is how a result gets fitted to the
            past: a sweep counts those tries honestly.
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

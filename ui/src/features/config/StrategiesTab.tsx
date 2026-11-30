// The configured strategies with their parameters and own limits, and the sweeps.
import { Alert, Badge, Button, Group, SimpleGrid, Stack, Text } from "@mantine/core";
import { IconPencil, IconPlus } from "@tabler/icons-react";
import { useState } from "react";

import type { StrategyDetailView, SweepView } from "../../api/types";
import { Field, Section } from "../../components/Section";
import { percent } from "../../lib/format";
import { Settings } from "./Settings";
import { BudgetsModal } from "./BudgetsModal";
import { StrategyModal, type StrategyTarget } from "./StrategyModal";
import { usePlugins } from "./useConfig";

function Strategy({
  strategy,
  onEdit,
}: {
  strategy: StrategyDetailView;
  onEdit: (() => void) | null;
}) {
  const limits = [
    strategy.risk_per_trade ? `risk per trade ${percent(strategy.risk_per_trade)}` : null,
    strategy.max_open_positions ? `${strategy.max_open_positions} positions` : null,
    strategy.max_position_size ? `position size ${percent(strategy.max_position_size)}` : null,
  ].filter(Boolean);
  return (
    <Section
      title={strategy.strategy_id}
      aside={
        <Group gap="xs">
          {strategy.budget ? (
            <Badge variant="light">budget {percent(strategy.budget)}</Badge>
          ) : (
            <Badge variant="outline" color="gray">
              no budget: does not run
            </Badge>
          )}
          {onEdit && (
            <Button size="compact-xs" variant="subtle" leftSection={<IconPencil size={12} />} onClick={onEdit}>
              Edit
            </Button>
          )}
        </Group>
      }
    >
      <Stack gap="xs">
        <Field label="Plugin">{strategy.plugin}</Field>
        <Field label="File">
          <code>{strategy.source}</code>
        </Field>
        <Field label="Own limits">{limits.length ? limits.join(", ") : "none: the profile's"}</Field>
        <Text size="sm" fw={600} mt="xs">
          Parameters
        </Text>
        <Settings settings={strategy.parameters} />
      </Stack>
    </Section>
  );
}

function Sweep({ sweep }: { sweep: SweepView }) {
  return (
    <Section
      title={sweep.name}
      aside={
        sweep.error ? (
          <Badge color="orange">cannot run</Badge>
        ) : (
          <Badge variant="light">{sweep.combinations} combinations</Badge>
        )
      }
    >
      {sweep.error ? (
        <Alert color="orange">{sweep.error}</Alert>
      ) : (
        <Stack gap="xs">
          <Field label="Varies">{sweep.strategy_id}</Field>
          <Settings settings={sweep.grid} />
        </Stack>
      )}
    </Section>
  );
}

export function StrategiesTab({
  strategies,
  cash,
  sweeps,
  paperStarted,
}: {
  strategies: StrategyDetailView[];
  cash: string | null | undefined;
  sweeps: SweepView[];
  paperStarted: boolean;
}) {
  const plugins = usePlugins();
  const [editing, setEditing] = useState<StrategyTarget | null>(null);
  const [budgeting, setBudgeting] = useState(false);
  const known = new Set(plugins.data?.plugins.map((p) => p.name) ?? []);

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Group gap="xs">
          <Text size="sm" c="dimmed">
            Budgets are fractions of equity, from <code>config/tyche.toml</code>.
          </Text>
          {cash && <Badge variant="outline">cash {percent(cash)}</Badge>}
        </Group>
        <Group gap="xs">
          <Button size="xs" variant="light" onClick={() => setBudgeting(true)}>
            Budgets…
          </Button>
          {plugins.data && plugins.data.plugins.length > 0 && (
            <Button
              size="xs"
              variant="light"
              leftSection={<IconPlus size={14} />}
              onClick={() =>
                setEditing({ name: null, plugin: plugins.data.plugins[0]?.name ?? "", parameters: {} })
              }
            >
              New strategy
            </Button>
          )}
        </Group>
      </Group>
      <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="lg">
        {strategies.map((s) => (
          <Strategy
            key={s.strategy_id}
            strategy={s}
            onEdit={
              plugins.data && known.has(s.plugin)
                ? () =>
                    setEditing({ name: s.strategy_id, plugin: s.plugin, parameters: s.parameters })
                : null
            }
          />
        ))}
      </SimpleGrid>
      <Text fw={600}>Sweeps in config/sweeps/</Text>
      {sweeps.length === 0 ? (
        <Text size="sm" c="dimmed">
          None.
        </Text>
      ) : (
        <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="lg">
          {sweeps.map((s) => (
            <Sweep key={s.name} sweep={s} />
          ))}
        </SimpleGrid>
      )}
      {editing && plugins.data && (
        <StrategyModal
          key={editing.name ?? "new"}
          target={editing}
          onClose={() => setEditing(null)}
          plugins={plugins.data}
          paperStarted={paperStarted}
        />
      )}
      {budgeting && (
        <BudgetsModal
          strategies={strategies}
          onClose={() => setBudgeting(false)}
          paperStarted={paperStarted}
        />
      )}
    </Stack>
  );
}

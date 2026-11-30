// The backtests' starting cash (ADR-0047, E3). Backtests only: the paper account's cash
// is IBKR's. The holdout date in the same table is never written from here.
import { Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useState } from "react";

import type { MarketView, SaveView } from "../../api/types";
import { ErrorAlert } from "../../components/ErrorAlert";
import { useCurrentRun } from "../runs/useRun";
import { SavedAlert } from "./SavedAlert";
import { useSaveStartingCash } from "./useConfig";

const AMOUNT = /^[0-9]{1,9}(\.[0-9]{1,2})?$/;

export function StartingCashModal({ market, onClose }: { market: MarketView; onClose: () => void }) {
  const save = useSaveStartingCash();
  const running = useCurrentRun().data?.state === "running";
  const [amount, setAmount] = useState(market.starting_cash_amount);
  const [saved, setSaved] = useState<SaveView | null>(null);
  const ok = AMOUNT.test(amount) && Number(amount) > 0;

  return (
    <Modal opened onClose={onClose} title="Backtests' starting cash">
      {saved ? (
        <Stack gap="sm">
          <SavedAlert saved={saved} />
          <Group justify="flex-end">
            <Button onClick={onClose}>Done</Button>
          </Group>
        </Stack>
      ) : (
        <Stack gap="sm">
          <TextInput
            label={`Amount (${market.currency})`}
            description="What every backtest starts from. Paper and live use the real account's cash"
            value={amount}
            onChange={(event) => setAmount(event.currentTarget.value.trim().replaceAll(",", ""))}
            error={ok || amount === "" ? undefined : "an amount above 0, e.g. 1000"}
            data-autofocus
          />
          <Text size="xs" c="dimmed">
            Tip: set it to the account you will really trade, so backtests show what costs do
            at that size. Research, Capital compares several sizes at once.
          </Text>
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
            <Button
              disabled={!ok || running}
              loading={save.isPending}
              onClick={() => save.mutate({ amount }, { onSuccess: setSaved })}
            >
              Save
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

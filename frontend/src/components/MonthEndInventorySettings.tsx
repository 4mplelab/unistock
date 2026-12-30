import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchSettings, updateSetting } from "../api/client";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { NumberInput } from "@/components/ui/number-input";
import { useSaveFeedback } from "@/hooks/useSaveFeedback";
import SaveFlashCheck from "@/components/SaveFlashCheck";
import FieldError from "@/components/FieldError";

const MONTHS_KEY = "month_end_inventory.months";
const REMINDER_DAYS_KEY = "month_end_inventory.reminder_days";
const ALL_MONTHS = Array.from({ length: 12 }, (_, i) => i + 1);

export default function MonthEndInventorySettings() {
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["settings"], queryFn: fetchSettings });
  const mutation = useMutation({
    mutationFn: ({ key, value }: { key: string; value: string }) => updateSetting(key, value),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["settings"] }),
  });
  const feedback = useSaveFeedback();

  const settingsMap = Object.fromEntries((data ?? []).map((s) => [s.key, s.value]));
  const months = (settingsMap[MONTHS_KEY] ?? "12").split(",").filter(Boolean).map(Number);
  const savedReminderDays = settingsMap[REMINDER_DAYS_KEY] ?? "7";
  const [reminderDays, setReminderDays] = useState(savedReminderDays);
  useEffect(() => setReminderDays(savedReminderDays), [savedReminderDays]);

  function toggleMonth(month: number, checked: boolean) {
    const next = ALL_MONTHS.filter((m) => (m === month ? checked : months.includes(m)));
    mutation.mutate({ key: MONTHS_KEY, value: next.join(",") }, feedback.callbacks(MONTHS_KEY));
  }

  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle>月末在庫</CardTitle>
        <CardDescription>選んだ月の末日の在庫を、自動で保存します。決算や棚卸の記録に使えます</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-6">
        {isLoading && <p className="text-sm text-muted-foreground">読み込み中...</p>}
        {error && <p className="text-sm text-destructive">読み込みに失敗しました: {(error as Error).message}</p>}

        {!isLoading && !error && (
          <>
            <div className="grid gap-1.5">
              <div className="flex items-center gap-2">
                <p className="text-sm font-medium">在庫を保存する月</p>
                <SaveFlashCheck show={feedback.isFlashing(MONTHS_KEY)} />
              </div>
              <div className="flex flex-wrap gap-x-5 gap-y-2">
                {ALL_MONTHS.map((m) => (
                  <label key={m} className="flex items-center gap-1.5 text-sm">
                    <input
                      type="checkbox"
                      className="size-4 accent-primary"
                      checked={months.includes(m)}
                      disabled={mutation.isPending}
                      onChange={(e) => toggleMonth(m, e.target.checked)}
                    />
                    {m}月
                  </label>
                ))}
              </div>
              <FieldError message={feedback.errorFor(MONTHS_KEY)} />
            </div>

            <div className="grid gap-1.5">
              <Label htmlFor="month_end_reminder_days">お知らせ</Label>
              <p className="text-xs text-muted-foreground-subtle">
                在庫を実物に合わせるためのお知らせです。届け先は「通知」で設定します
              </p>
              <div className="flex items-center gap-2">
                <span className="shrink-0 text-sm text-muted-foreground-subtle">月末の</span>
                <NumberInput
                  id="month_end_reminder_days"
                  value={reminderDays}
                  onChange={setReminderDays}
                  onBlur={() =>
                    mutation.mutate(
                      { key: REMINDER_DAYS_KEY, value: reminderDays },
                      feedback.callbacks(REMINDER_DAYS_KEY)
                    )
                  }
                  className="w-20 text-right"
                />
                <span className="shrink-0 text-sm text-muted-foreground-subtle">日前</span>
                <SaveFlashCheck show={feedback.isFlashing(REMINDER_DAYS_KEY)} />
              </div>
              <FieldError message={feedback.errorFor(REMINDER_DAYS_KEY)} />
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

import { useMutation, useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { exportInventorySnapshotCsv, fetchInventorySnapshots } from "../api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import FieldError from "@/components/FieldError";
import Hint from "@/components/Hint";
import { formatDateTime } from "@/lib/datetime";
import { formatNumber } from "@/lib/format";

export default function MonthEndInventoryPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["inventory-snapshots"],
    queryFn: fetchInventorySnapshots,
  });
  const exportMutation = useMutation({ mutationFn: exportInventorySnapshotCsv });

  return (
    <div>
      <div className="mb-10">
        <h1 className="text-3xl font-semibold tracking-tight">月末在庫</h1>
        <p className="mt-1 text-sm text-muted-foreground-subtle">
          設定した月の末日の在庫を、自動で保存した記録です
        </p>
      </div>
      <FieldError message={exportMutation.error ? (exportMutation.error as Error).message : null} />

      <Card className="py-0">
        <CardContent className="p-0">
          {isLoading && <p className="py-12 text-center text-sm text-muted-foreground">読み込み中...</p>}
          {error && (
            <p className="py-12 text-center text-sm text-destructive">
              読み込みに失敗しました: {(error as Error).message}
            </p>
          )}
          {!isLoading && !error && data && data.length === 0 && (
            <p className="py-12 text-center text-sm text-muted-foreground">月末在庫はまだありません。</p>
          )}

          {!isLoading && !error && data && data.length > 0 && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>対象日</TableHead>
                  <TableHead>取得日時</TableHead>
                  <TableHead className="text-right">部品</TableHead>
                  <TableHead className="text-right">中間品</TableHead>
                  <TableHead className="text-right">合計金額</TableHead>
                  <TableHead className="text-right">在庫がマイナス</TableHead>
                  <TableHead className="text-right">単価が未入力</TableHead>
                  <TableHead className="sticky right-0 w-10 bg-muted px-2 last:pr-2" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell className="whitespace-nowrap">{s.snapshot_date.replace(/-/g, "/")}</TableCell>
                    <TableCell className="whitespace-nowrap">{formatDateTime(s.taken_at)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatNumber(s.part_count)}件</TableCell>
                    <TableCell className="text-right tabular-nums">{formatNumber(s.assembly_count)}件</TableCell>
                    <TableCell className="text-right tabular-nums">¥{formatNumber(s.total_amount)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatNumber(s.negative_stock_count)}件</TableCell>
                    <TableCell className="text-right tabular-nums">{formatNumber(s.missing_cost_count)}件</TableCell>
                    <TableCell className="sticky right-0 bg-card px-2 last:pr-2">
                      <Hint label="エクスポート">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label="エクスポート"
                          disabled={exportMutation.isPending}
                          onClick={() => exportMutation.mutate(s)}
                        >
                          <Download />
                        </Button>
                      </Hint>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <p className="mt-4 text-xs text-muted-foreground-subtle">
        合計金額は在庫×単価の合計です(単価が未入力の部品は0円扱い)。
      </p>
    </div>
  );
}

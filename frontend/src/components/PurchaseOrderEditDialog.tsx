import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { updatePurchaseOrder } from "../api/client";
import type { PurchaseOrder, PurchaseOrderUpdateInput, PurchaseType } from "../types/purchase_order";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NumberInput } from "@/components/ui/number-input";
import FieldError from "@/components/FieldError";
import { useSaveFeedback } from "@/hooks/useSaveFeedback";
import { toDatetimeLocalInput } from "@/lib/datetime";
import { PURCHASE_TYPE_HINT, PURCHASE_TYPE_LABEL } from "@/lib/purchaseOrder";

const selectClass =
  "h-9 rounded-lg border border-input bg-card px-2.5 py-1 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";

/** 開くたびに発注の現在の内容から始めるため、呼び出し側は表示するときだけマウントする */
export default function PurchaseOrderEditDialog({ order, onClose }: { order: PurchaseOrder; onClose: () => void }) {
  const queryClient = useQueryClient();
  const feedback = useSaveFeedback();
  const initialOrderedAt = toDatetimeLocalInput(order.ordered_at);
  const [purchaseType, setPurchaseType] = useState<PurchaseType>(order.purchase_type);
  const [supplier, setSupplier] = useState(order.supplier ?? "");
  const [supplierOrderNo, setSupplierOrderNo] = useState(order.supplier_order_no ?? "");
  const [amount, setAmount] = useState(order.amount != null ? String(order.amount) : "");
  const [orderedAt, setOrderedAt] = useState(initialOrderedAt);
  const [expectedDeliveryDate, setExpectedDeliveryDate] = useState(order.expected_delivery_date ?? "");
  const [note, setNote] = useState(order.note ?? "");

  const mutation = useMutation({
    mutationFn: () => {
      const input: Partial<PurchaseOrderUpdateInput> = {
        purchase_type: purchaseType,
        supplier: supplier.trim() || null,
        supplier_order_no: supplierOrderNo.trim() || null,
        amount: amount === "" ? null : Number(amount),
        expected_delivery_date: expectedDeliveryDate || null,
        note: note.trim() || null,
      };
      // 入力欄は分までしか持たないため、変えていないときは送らない(秒が切り捨てられるのを防ぐ)
      if (orderedAt !== initialOrderedAt) input.ordered_at = new Date(orderedAt).toISOString();
      return updatePurchaseOrder(order.id, input);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      setTimeout(onClose, 500);
    },
  });

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>発注を編集</DialogTitle>
          <DialogDescription>
            発注#{order.id}「{order.part_name}」
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <div className="grid gap-1.5">
            <Label htmlFor="po_purchase_type">種別</Label>
            <select
              id="po_purchase_type"
              className={selectClass}
              value={purchaseType}
              onChange={(e) => setPurchaseType(e.target.value as PurchaseType)}
            >
              {Object.entries(PURCHASE_TYPE_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <p className="text-xs text-muted-foreground-subtle">{PURCHASE_TYPE_HINT}</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid content-start gap-1.5">
              <Label htmlFor="po_supplier">購入先</Label>
              <Input id="po_supplier" maxLength={100} value={supplier} onChange={(e) => setSupplier(e.target.value)} />
            </div>
            <div className="grid content-start gap-1.5">
              <Label htmlFor="po_supplier_order_no">注文番号</Label>
              <Input
                id="po_supplier_order_no"
                maxLength={100}
                value={supplierOrderNo}
                onChange={(e) => setSupplierOrderNo(e.target.value)}
              />
            </div>
            <div className="grid content-start gap-1.5">
              <Label htmlFor="po_amount">支払額（円）</Label>
              <NumberInput id="po_amount" value={amount} onChange={setAmount} className="text-right" />
            </div>
            <div className="grid content-start gap-1.5">
              <Label htmlFor="po_expected_delivery_date">納品予定日</Label>
              <Input
                id="po_expected_delivery_date"
                type="date"
                value={expectedDeliveryDate}
                onChange={(e) => setExpectedDeliveryDate(e.target.value)}
              />
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="po_ordered_at">
              発注日時 <span className="text-destructive">*</span>
            </Label>
            <Input
              id="po_ordered_at"
              type="datetime-local"
              value={orderedAt}
              onChange={(e) => setOrderedAt(e.target.value)}
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="po_note">メモ</Label>
            <Input id="po_note" maxLength={255} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
        </div>
        <FieldError message={feedback.errorFor("save")} />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            キャンセル
          </Button>
          <Button
            disabled={!orderedAt || mutation.isPending}
            onClick={() => mutation.mutate(undefined, feedback.callbacks("save"))}
          >
            {feedback.isFlashing("save") ? (
              <span className="inline-flex items-center gap-1">
                <Check className="size-4" />
                保存しました
              </span>
            ) : mutation.isPending ? (
              "保存中..."
            ) : (
              "保存"
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

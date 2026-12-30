export interface InventorySnapshot {
  id: number;
  snapshot_date: string;
  taken_at: string;
  part_count: number;
  assembly_count: number;
  total_amount: number;
  negative_stock_count: number;
  missing_cost_count: number;
}

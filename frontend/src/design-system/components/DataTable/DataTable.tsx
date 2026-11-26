import { DataGrid, type DataGridProps } from "@mui/x-data-grid";

import { tokens } from "../../theme";

const ROW_HEIGHT = 37;
const PAGE_SIZE = 25;

export type DataTableProps = Pick<DataGridProps, "rows" | "columns" | "getRowId" | "onRowClick">;

/**
 * The kit's table: Label header, 37 px rows, sorting and 25-row pages.
 * Empty, loading and error states are the page's job, not the table's.
 */
export function DataTable({ rows, columns, getRowId, onRowClick }: DataTableProps) {
  return (
    <DataGrid
      rows={rows}
      columns={columns}
      getRowId={getRowId}
      onRowClick={onRowClick}
      autoHeight
      rowHeight={ROW_HEIGHT}
      columnHeaderHeight={ROW_HEIGHT}
      initialState={{ pagination: { paginationModel: { pageSize: PAGE_SIZE } } }}
      pageSizeOptions={[PAGE_SIZE]}
      disableColumnMenu
      disableRowSelectionOnClick={!onRowClick}
      sx={{
        "--DataGrid-t-color-border-base": tokens.color.surfaceSecondary,
        borderColor: tokens.color.surfaceSecondary,
        borderRadius: tokens.radius.md,
        typography: "body",
        "& .MuiDataGrid-columnHeaders, & .MuiDataGrid-columnHeader, & .MuiDataGrid-filler": {
          bgcolor: tokens.color.tableHeader,
        },
        "& .MuiDataGrid-cell, & .MuiDataGrid-columnHeader": { px: tokens.space.md },
        "& .MuiTablePagination-displayedRows": {
          typography: "small",
          color: tokens.color.textSecondary,
        },
        "& .MuiDataGrid-columnHeaderTitle": {
          typography: "label",
          color: tokens.color.textSecondary,
        },
        "& .MuiDataGrid-row:hover": { bgcolor: tokens.color.tableHeader },
        "& .MuiDataGrid-row.Mui-selected, & .MuiDataGrid-row.Mui-selected:hover": {
          bgcolor: "primary.light",
        },
        "& .MuiDataGrid-cell:focus, & .MuiDataGrid-columnHeader:focus": { outline: "none" },
      }}
    />
  );
}

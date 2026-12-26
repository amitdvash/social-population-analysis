import Box from "@mui/material/Box";
import { useTheme } from "@mui/material/styles";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { DataGrid, type DataGridProps } from "@mui/x-data-grid";
import { useMemo } from "react";

import { tokens } from "../../theme";

const ROW_HEIGHT = 37;
export const PAGE_SIZE = 25;
// On a phone a flexible column shrinks no further than this; past it the table scrolls
// sideways inside its card, instead of squeezing the column or widening the page. Desktop
// keeps DataGrid's own minimum, so its layout stays as drawn.
const PHONE_FLEX_COLUMN_MIN_WIDTH = 160;

export type DataTableProps = Pick<DataGridProps, "rows" | "columns" | "getRowId" | "onRowClick"> & {
  /** For a short summary table, e.g. on an overview: no page footer. */
  hideFooter?: boolean;
  /** Taller rows for cells with a progress bar or a button; 37 px by default. */
  rowHeight?: number;
  /**
   * For rows the server pages: `rows` are the shown page, `page` counts from 0. Sorting is
   * off, since sorting one page would mislead.
   */
  serverPagination?: {
    rowCount: number;
    page: number;
    onPageChange: (page: number) => void;
    /** Keeps the shown rows and marks them as loading, while the next page arrives. */
    loading?: boolean;
  };
};

/**
 * The kit's table: Label header, 37 px rows, sorting and 25-row pages.
 * Empty, loading and error states are the page's job, not the table's.
 */
export function DataTable({
  rows,
  columns,
  getRowId,
  onRowClick,
  hideFooter,
  rowHeight = ROW_HEIGHT,
  serverPagination,
}: DataTableProps) {
  const isPhone = useMediaQuery(useTheme().breakpoints.down("md"), { noSsr: true });
  // Memoised: DataGrid rebuilds its column state whenever it gets a new array.
  const shownColumns = useMemo(
    () =>
      isPhone
        ? columns.map((column) =>
            column.flex && column.minWidth === undefined
              ? { ...column, minWidth: PHONE_FLEX_COLUMN_MIN_WIDTH }
              : column,
          )
        : columns,
    [columns, isPhone],
  );

  return (
    <DataGrid
      rows={rows}
      columns={shownColumns}
      getRowId={getRowId}
      onRowClick={onRowClick}
      hideFooter={hideFooter}
      autoHeight
      rowHeight={rowHeight}
      columnHeaderHeight={ROW_HEIGHT}
      {...(serverPagination
        ? {
            paginationMode: "server" as const,
            rowCount: serverPagination.rowCount,
            paginationModel: { page: serverPagination.page, pageSize: PAGE_SIZE },
            onPaginationModelChange: ({ page }: { page: number }) =>
              serverPagination.onPageChange(page),
            loading: serverPagination.loading,
            disableColumnSorting: true,
          }
        : { initialState: { pagination: { paginationModel: { pageSize: PAGE_SIZE } } } })}
      pageSizeOptions={[PAGE_SIZE]}
      disableColumnMenu
      disableRowSelectionOnClick
      sx={{
        "--DataGrid-t-color-border-base": tokens.color.surfaceSecondary,
        borderColor: tokens.color.surfaceSecondary,
        borderRadius: tokens.radius.md,
        // autoHeight already fits the rows; growing would leave empty space in a tall card.
        flex: "none",
        typography: "body",
        "& .MuiDataGrid-columnHeaders, & .MuiDataGrid-columnHeader, & .MuiDataGrid-filler": {
          bgcolor: tokens.color.tableHeader,
        },
        "& .MuiDataGrid-cell, & .MuiDataGrid-columnHeader": { px: tokens.space.md },
        "& .MuiTablePagination-displayedRows": {
          typography: "small",
          color: "text.secondary",
        },
        "& .MuiDataGrid-columnHeaderTitle": {
          typography: "label",
          color: "text.secondary",
        },
        "& .MuiDataGrid-row:hover": { bgcolor: tokens.color.tableHeader },
        // A button in a cell fits the row; the phone touch-target minimum would clip it.
        "& .MuiDataGrid-cell .MuiButton-root": { minHeight: "auto" },
        ...(onRowClick && { "& .MuiDataGrid-row": { cursor: "pointer" } }),
        // No ring for a mouse click, but a clear one when the keyboard moves between cells.
        "& .MuiDataGrid-cell:focus, & .MuiDataGrid-columnHeader:focus": { outline: "none" },
        "& .MuiDataGrid-cell:focus-visible, & .MuiDataGrid-columnHeader:focus-visible": {
          outline: `2px solid ${tokens.color.accent}`,
          outlineOffset: -2,
        },
      }}
    />
  );
}

/**
 * A cell's text in Body strong, e.g. the row's name, centred in the 37 px row. A long text is
 * cut with an ellipsis; `suffix` stays whole after it.
 */
export function StrongCell({ children, suffix }: { children: React.ReactNode; suffix?: string }) {
  return (
    <Typography variant="bodyStrong" sx={{ display: "flex", alignItems: "center", height: "100%" }}>
      <Box
        component="span"
        sx={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
      >
        {children}
      </Box>
      {suffix && (
        <Box component="span" sx={{ flexShrink: 0, whiteSpace: "pre" }}>
          {suffix}
        </Box>
      )}
    </Typography>
  );
}

/** Centres a cell's content that isn't plain text, e.g. a badge or a button. */
export function CellBox({ children }: { children: React.ReactNode }) {
  return <Box sx={{ display: "flex", alignItems: "center", height: "100%" }}>{children}</Box>;
}

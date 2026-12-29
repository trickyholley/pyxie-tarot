// SPDX-License-Identifier: AGPL-3.0-or-later
import { errorMessage } from "@pyxie/api-client";
import { useEffect, useState } from "react";

const PAGE_SIZE = 20;

// Row/header heights (rem) matching TableRow's h-12.5 and the header row's default height -
// caps the table at one full page instead of a hardcoded number that drifts if PAGE_SIZE changes.
const ROW_HEIGHT_REM = 3.125;
const HEADER_HEIGHT_REM = 2.5;
export const maxTableHeight = `min(${PAGE_SIZE * ROW_HEIGHT_REM + HEADER_HEIGHT_REM}rem, calc(100vh - 14rem))`;

interface Page<T> {
  items: T[];
  total: number;
}

/**
 * Drives an admin list page's fetch-on-page-change state (items, pagination, loading, error).
 *
 * `fetchPage` must be `useCallback`-memoized by the caller against whatever filters it closes over
 * (search, date range, ...) - a change in its identity is what re-triggers the fetch here, alongside
 * `page` itself.
 */
export function useAdminList<T>(fetchPage: (skip: number, limit: number) => Promise<Page<T>>, loadError: string) {
  const [items, setItems] = useState<T[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);

  useEffect(() => {
    let cancelled = false;
    // oxlint-disable-next-line react/set-state-in-effect -- resets loading state before an async fetch
    setLoading(true);

    fetchPage((page - 1) * PAGE_SIZE, PAGE_SIZE)
      .then((result) => {
        if (!cancelled) {
          setItems(result.items);
          setTotal(result.total);
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(errorMessage(err, loadError));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [fetchPage, page, loadError]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return { items, setItems, totalPages, loading, error, page, setPage };
}

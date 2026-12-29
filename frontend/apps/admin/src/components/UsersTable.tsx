// SPDX-License-Identifier: AGPL-3.0-or-later
import { Licence, Role, User } from "@pyxie/api-client";
import {
  Badge,
  Button,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@pyxie/ui";
import { Gift, Pencil, Trash2, Undo2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import TruncatedText from "@/components/TruncatedText";
import { compAction } from "@/lib/compAction";
import { maxTableHeight } from "@/lib/useAdminList";

interface UsersTableProps {
  users: User[];
  onEdit: (user: User) => void;
  onRoleChange: (user: User, role: Role) => void;
  onComp: (user: User) => void;
  onDelete: (user: User) => void;
}

export default function UsersTable({ users, onEdit, onRoleChange, onComp, onDelete }: UsersTableProps) {
  const { t } = useTranslation(["users", "common"]);
  return (
    <div className="overflow-y-auto *:data-[slot=table-container]:overflow-visible" style={{ height: maxTableHeight }}>
      <Table className="table-fixed">
        <TableHeader className="sticky top-0 z-10 bg-background">
          <TableRow className="bg-muted hover:bg-muted">
            <TableHead className="w-2/12">{t("table.username")}</TableHead>
            <TableHead className="w-2/12">{t("table.email")}</TableHead>
            <TableHead className="w-2/12">{t("table.role")}</TableHead>
            <TableHead className="w-2/12">{t("table.licence")}</TableHead>
            <TableHead className="w-2/12">{t("common:created")}</TableHead>
            <TableHead className="w-2/12" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.map((user) => (
            <TableRow key={user.id} className="h-12.5">
              <TableCell>
                <TruncatedText value={user.username} />
              </TableCell>
              <TableCell>
                <TruncatedText value={user.email} />
              </TableCell>
              <TableCell>
                <Select
                  value={user.role}
                  onValueChange={(role) => role !== null && role !== user.role && onRoleChange(user, role)}
                >
                  <SelectTrigger size="sm">
                    <Badge variant={user.role === Role.ADMIN ? "default" : "secondary"}>
                      <SelectValue />
                    </Badge>
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={Role.USER}>{t("roleFilter.user")}</SelectItem>
                    <SelectItem value={Role.ADMIN}>{t("roleFilter.admin")}</SelectItem>
                  </SelectContent>
                </Select>
              </TableCell>
              <TableCell>
                <Badge variant="outline">{t(`licence.${user.licence}`)}</Badge>
              </TableCell>
              <TableCell>{new Date(user.created_at).toLocaleDateString()}</TableCell>
              <TableCell>
                <div className="flex gap-1">
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={t(`compDialog.${compAction(user)}.title`)}
                    disabled={user.licence === Licence.PERPETUAL}
                    onClick={() => onComp(user)}
                  >
                    {compAction(user) === "grant" ? <Gift /> : <Undo2 />}
                  </Button>
                  <Button variant="ghost" size="icon-xs" onClick={() => onEdit(user)}>
                    <Pencil />
                  </Button>
                  <Button variant="ghost" size="icon-xs" onClick={() => onDelete(user)}>
                    <Trash2 />
                  </Button>
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

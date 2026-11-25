# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Give the entries posted before the module was installed their place in the posting order."""

from .models.account_move import POSTING_SEQUENCE


def post_init_hook(env):
    env.cr.execute(
        """
        WITH ordered AS (
            SELECT id, row_number() OVER (ORDER BY id) AS place
              FROM account_move
             WHERE state = 'posted' AND tr_book_posting_seq IS NULL
        )
        UPDATE account_move AS move
           SET tr_book_posting_seq = ordered.place
          FROM ordered
         WHERE move.id = ordered.id
        """
    )
    env.cr.execute("SELECT COALESCE(MAX(tr_book_posting_seq), 0) FROM account_move")
    highest = env.cr.fetchone()[0]
    if highest:
        env.cr.execute(f"SELECT setval('{POSTING_SEQUENCE}', %s)", [highest])

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-02 - smart-voca - 마이그레이션: 설정에 학습 통계 공개 여부(stats_public) 추가 (VOCA-FR-052)
# 파일 위치: src/web/db/migrations/versions/
#
# 기존 회원은 모두 비공개(0)로 시작한다. 공개는 본인이 설정 화면에서 켠다.

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('settings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('stats_public', sa.Boolean(), server_default=sa.text('0'), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('settings', schema=None) as batch_op:
        batch_op.drop_column('stats_public')

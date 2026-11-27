"""grower requests and orchard layout

New tables
  service_requests   a grower's request from /demande (or taken on the phone)
  request_orchards   orchards of a request
  consents           the owner's agreement, who gave it and how
  tours              days an operator spends in one area (cheaper visits)
  outbox_messages    SMS / WhatsApp messages to send to growers
  phone_codes        one-time codes that check a phone number
  orchard_layouts    each version of an orchard's outline and tree grid
New columns
  customers.lang, customers.phone_verified_at
  orchards.declared, access_note, access_point, layout, layout_status, layout_revision
  visits.request_id, visits.period

Existing rows get: lang 'fr', layout_status 'none' (or 'declared' when a polygon exists), period 'any'.
Documented in docs/demande-et-verger/README.md §4.

Revision ID: 448d757a5965
Revises: 3b8c2d1e7a40
Create Date: 2026-11-20 16:17:06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '448d757a5965'
down_revision: Union[str, Sequence[str], None] = '3b8c2d1e7a40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('phone_codes',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('phone', sa.String(length=40), nullable=False),
    sa.Column('code_hash', sa.String(length=128), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('verified_token', sa.String(length=64), nullable=True),
    sa.Column('used', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('verified_token')
    )
    with op.batch_alter_table('phone_codes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_phone_codes_phone'), ['phone'], unique=False)

    op.create_table('tours',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('area', sa.String(length=120), nullable=False),
    sa.Column('lat', sa.Float(), nullable=False),
    sa.Column('lon', sa.Float(), nullable=False),
    sa.Column('radius_km', sa.Float(), nullable=False),
    sa.Column('operator_id', sa.Uuid(), nullable=True),
    sa.Column('capacity_visits', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['operator_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('tours', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_tours_day'), ['day'], unique=False)

    op.create_table('orchard_layouts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('orchard_id', sa.Uuid(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('none', 'declared', 'verified', name='layoutstatus', native_enum=False, length=20), nullable=False),
    sa.Column('document', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('created_by_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['orchard_id'], ['orchards.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('orchard_id', 'revision')
    )
    with op.batch_alter_table('orchard_layouts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_orchard_layouts_orchard_id'), ['orchard_id'], unique=False)

    op.create_table('service_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('ref', sa.String(length=16), nullable=False),
    sa.Column('track_token', sa.String(length=64), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Enum('awaiting_consent', 'submitted', 'scheduled', 'done', 'cancelled', 'rejected', name='requeststatus', native_enum=False, length=20), nullable=False),
    sa.Column('channel', sa.String(length=12), nullable=False),
    sa.Column('purpose', sa.String(length=20), nullable=False),
    sa.Column('deadline', sa.Date(), nullable=True),
    sa.Column('harvest_month', sa.String(length=7), nullable=False),
    sa.Column('wished_day', sa.Date(), nullable=True),
    sa.Column('wished_period', sa.String(length=12), nullable=False),
    sa.Column('tour_id', sa.Uuid(), nullable=True),
    sa.Column('someone_present', sa.Boolean(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('price_estimate_dt', sa.Float(), nullable=False),
    sa.Column('duration_min', sa.Integer(), nullable=False),
    sa.Column('owner_name', sa.String(length=160), nullable=False),
    sa.Column('owner_phone', sa.String(length=40), nullable=False),
    sa.Column('consent_token', sa.String(length=64), nullable=True),
    sa.Column('team_note', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['tour_id'], ['tours.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('consent_token')
    )
    with op.batch_alter_table('service_requests', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_service_requests_customer_id'), ['customer_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_service_requests_ref'), ['ref'], unique=True)
        batch_op.create_index(batch_op.f('ix_service_requests_track_token'), ['track_token'], unique=True)

    op.create_table('consents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('given_by', sa.String(length=160), nullable=False),
    sa.Column('phone', sa.String(length=40), nullable=False),
    sa.Column('method', sa.String(length=20), nullable=False),
    sa.Column('text_version', sa.String(length=20), nullable=False),
    sa.Column('given_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['request_id'], ['service_requests.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('consents', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_consents_request_id'), ['request_id'], unique=False)

    op.create_table('outbox_messages',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=True),
    sa.Column('to_phone', sa.String(length=40), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['request_id'], ['service_requests.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('outbox_messages', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_outbox_messages_request_id'), ['request_id'], unique=False)

    op.create_table('request_orchards',
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('orchard_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['orchard_id'], ['orchards.id'], ),
    sa.ForeignKeyConstraint(['request_id'], ['service_requests.id'], ),
    sa.PrimaryKeyConstraint('request_id', 'orchard_id')
    )
    with op.batch_alter_table('customers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('lang', sa.String(length=2), nullable=False, server_default='fr'))
        batch_op.add_column(sa.Column('phone_verified_at', sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table('orchards', schema=None) as batch_op:
        batch_op.add_column(sa.Column('declared', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True))
        batch_op.add_column(sa.Column('access_note', sa.Text(), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('access_point', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True))
        batch_op.add_column(sa.Column('layout', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True))
        batch_op.add_column(sa.Column('layout_status', sa.Enum('none', 'declared', 'verified', name='layoutstatus', native_enum=False, length=20), nullable=False, server_default='none'))
        batch_op.add_column(sa.Column('layout_revision', sa.Integer(), nullable=False, server_default='0'))

    with op.batch_alter_table('visits', schema=None) as batch_op:
        batch_op.add_column(sa.Column('request_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('period', sa.String(length=12), nullable=False, server_default='any'))
        batch_op.create_index(batch_op.f('ix_visits_request_id'), ['request_id'], unique=False)
        batch_op.create_foreign_key('fk_visits_request_id', 'service_requests', ['request_id'], ['id'])

    op.execute("UPDATE orchards SET layout_status = 'declared' WHERE polygon IS NOT NULL")



def downgrade() -> None:
    with op.batch_alter_table('visits', schema=None) as batch_op:
        batch_op.drop_constraint('fk_visits_request_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_visits_request_id'))
        batch_op.drop_column('period')
        batch_op.drop_column('request_id')

    with op.batch_alter_table('orchards', schema=None) as batch_op:
        batch_op.drop_column('layout_revision')
        batch_op.drop_column('layout_status')
        batch_op.drop_column('layout')
        batch_op.drop_column('access_point')
        batch_op.drop_column('access_note')
        batch_op.drop_column('declared')

    with op.batch_alter_table('customers', schema=None) as batch_op:
        batch_op.drop_column('phone_verified_at')
        batch_op.drop_column('lang')

    op.drop_table('request_orchards')
    with op.batch_alter_table('outbox_messages', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_outbox_messages_request_id'))

    op.drop_table('outbox_messages')
    with op.batch_alter_table('consents', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_consents_request_id'))

    op.drop_table('consents')
    with op.batch_alter_table('service_requests', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_service_requests_track_token'))
        batch_op.drop_index(batch_op.f('ix_service_requests_ref'))
        batch_op.drop_index(batch_op.f('ix_service_requests_customer_id'))

    op.drop_table('service_requests')
    with op.batch_alter_table('orchard_layouts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_orchard_layouts_orchard_id'))

    op.drop_table('orchard_layouts')
    with op.batch_alter_table('tours', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_tours_day'))

    op.drop_table('tours')
    with op.batch_alter_table('phone_codes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_phone_codes_phone'))

    op.drop_table('phone_codes')

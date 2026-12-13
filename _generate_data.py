import random
import numpy as np
import pandas as pd
from faker import Faker

fake = Faker('en_IN')  # Generates Indian names and phone numbers
np.random.seed(42)
random.seed(42)

NUM_CUSTOMERS = 500

# 1. Generate Master Identities (hidden truth used to create the 3 disconnected tables)
customers = []
for i in range(1, NUM_CUSTOMERS + 1):
  pan = f'ABCDE{1000+i}F'
  phone = f'+9198{random.randint(10000000, 99999999)}'
  customers.append({
      'master_id': i,
      'name': fake.name(),
      'pan': pan,
      'phone': phone,
      'age': random.randint(24, 65),
  })
df_master = pd.DataFrame(customers)

# 2. System A: Deposits System (Uses PAN as ID)
deposits = []
for _, row in df_master.iterrows():
  acc_type = random.choices(
      ['Savings', 'Current', 'Fixed Deposit'], weights=[0.5, 0.2, 0.3]
  )[0]
  balance = round(random.uniform(25000, 1500000), 2)

  # Interest bank PAYS to customer (CASA is cheap, FD is expensive)
  interest_paid = (
      0.0
      if acc_type == 'Current'
      else (3.0 if acc_type == 'Savings' else 7.0)
  )

  # Simulate warning signs for CASA attrition (money leaving the bank)
  outflow_spike_pct = round(random.uniform(-10, 85), 1)
  app_logins_30d = random.randint(0, 25)

  # Target label for AI later: 1 if customer is about to drain their CASA account
  will_churn = (
      1
      if (
          acc_type in ['Savings', 'Current']
          and outflow_spike_pct > 50
          and app_logins_30d < 5
      )
      else 0
  )

  deposits.append({
      'account_id': f'DEP-{10000 + row["master_id"]}',
      'customer_name': row['name'],
      'pan_number': row['pan'],
      'account_type': acc_type,
      'balance_inr': balance,
      'interest_rate_paid': interest_paid,
      'outflow_spike_pct': outflow_spike_pct,
      'app_logins_30d': app_logins_30d,
      'will_churn': will_churn,
  })
pd.DataFrame(deposits).to_csv('deposits_system.csv', index=False)

# 3. System B: Home Loans System (Uses PAN as ID, only 40% of customers have a home loan)
home_loans = []
loan_customers = df_master.sample(frac=0.4, random_state=42)
for _, row in loan_customers.iterrows():
  loan_amt = round(random.uniform(1500000, 8000000), 2)
  interest_charged = round(
      random.uniform(8.2, 10.5), 2
  )  # Interest bank EARNS
  days_past_due = random.choices([0, 15, 45, 90], weights=[0.8, 0.1, 0.06, 0.04])[
      0
  ]

  home_loans.append({
      'loan_id': f'HL-{5000 + row["master_id"]}',
      'pan_number': row['pan'],
      'home_loan_amount': loan_amt,
      'hl_interest_rate': interest_charged,
      'hl_days_past_due': days_past_due,
  })
pd.DataFrame(home_loans).to_csv('home_loans_system.csv', index=False)

# 4. System C: Credit Cards System (Uses PHONE instead of PAN! Simulates disconnected legacy DB)
credit_cards = []
cc_customers = df_master.sample(frac=0.6, random_state=99)
for _, row in cc_customers.iterrows():
  limit = random.choice([50000, 100000, 250000, 500000])
  utilization = round(random.uniform(5, 98), 1)
  missed_payments = random.choices([0, 1, 2, 3], weights=[0.75, 0.15, 0.07, 0.03])[
      0
  ]

  credit_cards.append({
      'card_id': f'CC-{8000 + row["master_id"]}',
      'phone_number': row['phone'],
      'cc_limit': limit,
      'cc_utilization_pct': utilization,
      'cc_missed_payments': missed_payments,
  })
pd.DataFrame(credit_cards).to_csv('credit_cards_system.csv', index=False)

# 5. CRM Identity Bridge (Maps PAN to Phone so our FDE pipeline can join them)
df_master[['pan', 'phone']].to_csv('crm_identity_map.csv', index=False)

print('✅ Success! Created 4 separate CSV files simulating disconnected bank systems.')

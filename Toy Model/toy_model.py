from pathlib import Path

import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

# Load the data prepared by our teammate
project_folder = Path(__file__).resolve().parent
data = pd.read_csv(project_folder / "data" / "initial_matches.csv")

data["Date"] = pd.to_datetime(data["Date"], format="%Y-%m-%d")
data = data.sort_values("Date", kind="stable").reset_index(drop=True)

# Split near the middle and keep the same date together
cutoff_date = data.iloc[len(data) // 2]["Date"]
train = data[data["Date"] < cutoff_date]
test = data[data["Date"] >= cutoff_date]

# Team names are inputs and the result is the answer
X_train = train[["HomeTeam", "AwayTeam"]]
y_train = train["FTR"]

X_test = test[["HomeTeam", "AwayTeam"]]
y_test = test["FTR"]

# The baseline always predicts the most common training result
baseline = DummyClassifier(strategy="most_frequent")
baseline.fit(X_train, y_train)

# Turn team names into numbers, then train the model
model = Pipeline([
    ("encoder", OneHotEncoder(handle_unknown="ignore")),
    ("classifier", LogisticRegression(max_iter=1000)),
])
model.fit(X_train, y_train)

print(f"Training matches: {len(train)}")
print(f"Testing matches: {len(test)}")
print(f"Test period starts: {cutoff_date.date()}")

# Compare both models on the same test matches
for name, classifier in [
    ("Baseline", baseline),
    ("Logistic Regression", model),
]:
    predictions = classifier.predict(X_test)

    accuracy = accuracy_score(y_test, predictions)
    macro_f1 = f1_score(
        y_test,
        predictions,
        labels=["H", "D", "A"],
        average="macro",
        zero_division=0,
    )

    print(f"\n{name}")
    print(f"Accuracy: {accuracy:.3f}")
    print(f"Macro F1: {macro_f1:.3f}")
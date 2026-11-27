from pathlib import Path

import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

# Load the combined file made by combine_data.py
project_folder = Path(__file__).resolve().parent
data = pd.read_csv(project_folder / "data" / "matches_with_ratings.csv")

data["Date"] = pd.to_datetime(data["Date"], format="%Y-%m-%d")
data = data.sort_values("Date", kind="stable").reset_index(drop=True)

# Split near the middle and keep the same date together
#cutoff_date = data.iloc[len(data) // 2]["Date"]
split_ratio = 0.5
cutoff_index = int(len(data) * split_ratio)
cutoff_date = data.iloc[cutoff_index]["Date"]
train = data[data["Date"] < cutoff_date]
test = data[data["Date"] >= cutoff_date]

# Rating columns are the inputs and the result is the answer
rating_columns = ["Overall", "Attack", "Midfield", "Defence"]
feature_columns = (
    [f"Home_{c}" for c in rating_columns]
    + [f"Away_{c}" for c in rating_columns]
    + [f"Diff_{c}" for c in rating_columns]
)

X_train, y_train = train[feature_columns], train["FTR"]
X_test, y_test = test[feature_columns], test["FTR"]

# The baseline always predicts the most common training result
baseline = DummyClassifier(strategy="most_frequent")
baseline.fit(X_train, y_train)

# Scale the ratings, then train the model
# class_weight="balanced" stops the model from ignoring draws
model = Pipeline([
    ("scaler", StandardScaler()),
    ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced")),
])
model.fit(X_train, y_train)

print(f"Training matches: {len(train)}")
print(f"Testing matches: {len(test)}")
print(f"Test period starts: {cutoff_date.date()}")

for name, classifier in [
    ("Baseline", baseline),
    ("Logistic Regression + ratings", model),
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

# Save the predictions so they can be inspected
results = test[["Date", "HomeTeam", "AwayTeam", "FTR"]].copy()
results["Predicted"] = model.predict(X_test)
results.to_csv(project_folder / "data" / "predictions.csv", index=False)

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
import joblib

# Example training data
data = pd.read_csv('sample_training_data.csv')
X = data.drop('label', axis=1)
y = data['label']

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)
clf = RandomForestClassifier()
clf.fit(X_train, y_train)
joblib.dump(clf, 'model.pkl')

print("Model trained. Accuracy:", accuracy_score(y_test, clf.predict(X_test)))

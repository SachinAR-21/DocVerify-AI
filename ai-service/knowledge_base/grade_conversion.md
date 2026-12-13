# Grade conversion (sample data for DocVerify AI)

Foreign grades are converted to the German grading system (1.0 = best, 4.0 = lowest pass)
with the modified Bavarian formula.

## Modified Bavarian formula

German grade = 1 + 3 x (Nmax - Nd) / (Nmax - Nmin)

- Nmax = best possible grade in the foreign system
- Nmin = lowest passing grade in the foreign system
- Nd = the grade of the applicant

The result is rounded to one decimal place.

## Indian 10-point CGPA scale

Nmax = 10, Nmin = 5 (for most universities).
Example: CGPA 8.2 -> 1 + 3 x (10 - 8.2) / (10 - 5) = 2.08 -> German grade 2.1.
A CGPA of 7.5 or higher is needed for the required German grade of 2.5.

## US 4.0 GPA scale

Nmax = 4.0, Nmin = 2.0.
Example: GPA 3.4 -> 1 + 3 x (4.0 - 3.4) / (4.0 - 2.0) = 1.9.

## Percentage scale (100 %)

Nmax = 100, Nmin = 40 (if the transcript does not say otherwise).
Example: 72 % -> 1 + 3 x (100 - 72) / (100 - 40) = 2.4.

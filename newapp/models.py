from django.db import models

# Create your models here.
class reg(models.Model):
  username=models.CharField(max_length=100)
  email=models.CharField(max_length=100,unique=True)
  phone=models.IntegerField()
  password=models.CharField(max_length=100)


from django.db import models

class Doctor(models.Model):
    full_name = models.CharField(max_length=255)
    license_no = models.CharField(max_length=150,null=True,blank=True)
    certificate = models.FileField(upload_to='doctorproof/',null=True,blank=True)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=15)
    specialization = models.CharField(max_length=100)
    experience = models.PositiveIntegerField()
    password = models.CharField(max_length=128)

    def __str__(self):
        return self.full_name
class DrugProperty(models.Model):
    name = models.CharField(max_length=200, unique=True, db_index=True)
    cid = models.IntegerField(unique=True, null=True, blank=True)
    smiles = models.TextField()
    mol_weight = models.FloatField()
    logp = models.FloatField()
    h_donors = models.IntegerField()
    h_acceptors = models.IntegerField(null=True, blank=True)
    rotatable_bonds = models.IntegerField(null=True, blank=True)
    tpsa = models.FloatField()
    formula = models.CharField(max_length=100, null=True, blank=True)
    image_file = models.ImageField(upload_to='drug_structures/', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} (CID: {self.cid})"        
class Appointment(models.Model):
    patient_name = models.CharField(max_length=50)
    email = models.EmailField(max_length=50)
    age = models.IntegerField()
    phone_number = models.IntegerField()
    gender = models.CharField(max_length=10)  
    location = models.CharField(max_length=100)
    time = models.CharField(max_length=10) 
    date = models.CharField(max_length=10) 
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    reg = models.ForeignKey(reg, on_delete=models.CASCADE,null=True,blank=True)
    paymentstatus = models.CharField(max_length=10, choices=[('Paid', 'Paid')], default='Pending')
    
    status = models.CharField(max_length=10, choices=[('Pending', 'Pending'), ('Approved', 'Approved'), ('Rejected', 'Rejected')], default='Pending')
    

    def __str__(self):
        return f"{self.patient_name} - {self.status}"




# models.py
class Transaction(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE)
    payment_id = models.CharField(max_length=100)
    order_id = models.CharField(max_length=100)
    signature = models.CharField(max_length=200)
    amount = models.IntegerField()
    datetime = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='Pending')

class FeedbackUser(models.Model):
    RATING_CHOICES = [
        (1, 'Very Poor'),
        (2, 'Poor'),
        (3, 'Average'),
        (4, 'Good'),
        (5, 'Excellent'),
    ]

    user=models.ForeignKey(reg, on_delete=models.CASCADE)
    feedback_text = models.TextField()
    rating = models.PositiveIntegerField(choices=RATING_CHOICES, default=3)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Feedback from {self.user.username} - Rating: {self.rating}"
    

class FeedbackDoctor(models.Model):
    RATING_CHOICES = [
        (1, 'Very Poor'),
        (2, 'Poor'),
        (3, 'Average'),
        (4, 'Good'),
        (5, 'Excellent'),
    ]

    doc=models.ForeignKey(Doctor, on_delete=models.CASCADE)
    feedback_text = models.TextField()
    rating = models.PositiveIntegerField(choices=RATING_CHOICES, default=3)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Feedback from {self.doc.full_name} - Rating: {self.rating}"
    


class UploadedImage(models.Model):
    image = models.ImageField(upload_to='uploads/')  # stored inside MEDIA_ROOT/uploads/

    def __str__(self):
        return str(self.image)



from django.db import models

GENDER_CHOICES = [
    ('M', 'Male'),
    ('F', 'Female'),
    ('O', 'Other'),
]

class PatientSubmission(models.Model):
    name = models.CharField(max_length=200)
    age = models.PositiveIntegerField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
    allergies = models.TextField(blank=True)
    pregnant = models.BooleanField(default=False)
    smokes = models.BooleanField(default=False)
    drinks = models.BooleanField(default=False)
    medicines_text = models.TextField(help_text="List currently taken medicines (one per line or comma-separated).")
    created_at = models.DateTimeField(auto_now_add=True)

    def medicines_list(self):
        tokens = []
        for line in self.medicines_text.splitlines():
            for part in line.split(','):
                name = part.strip()
                if name:
                    tokens.append(name.lower())
        # deduplicate while preserving order
        seen = set()
        out = []
        for t in tokens:
            if t not in seen:
                seen.add(t)
                out.append(t)
        return out

    def __str__(self):
        return f"{self.name} ({self.created_at.date()})"

class InteractionReport(models.Model):
    submission = models.ForeignKey(PatientSubmission, on_delete=models.CASCADE, related_name='reports')
    groq_response = models.TextField(blank=True)        # raw text from Groq
    ml_summary = models.TextField(blank=True)           # ML-based summary (probabilities)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Report for {self.submission.id} at {self.created_at}"

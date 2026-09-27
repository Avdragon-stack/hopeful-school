from django.contrib import admin
from .models import (Author, BookCategory, BookCopy, BookLoan, CounselingSession, DisciplineRecord, InventoryCategory,
                     InventoryItem, LibraryBook, RouteStop, StaffLeave, TransportAssignment, TransportRoute, Vehicle,
                     VehicleMaintenance)
admin.site.register([Author, BookCategory, BookCopy, BookLoan, CounselingSession, DisciplineRecord, InventoryCategory,
                     InventoryItem, LibraryBook, RouteStop, StaffLeave, TransportAssignment, TransportRoute, Vehicle,
                     VehicleMaintenance])

"""Common Indian first names and family names, in small Latin letters.

A question to Sarathi that holds one of them stays on this computer (`guard.py`). Names that are everyday English words,
such as Rose, Joy or Ram, are left out: they would keep harmless questions here.

shortcut: a list is never complete, so a rare name or an unusual spelling can be missed. When real customers are in the
system, switch the online model off or use a tool that finds names."""

from __future__ import annotations

import re
from typing import Final

_FIRST: Final = """
aadhya aarav aarti abdul abhay abhijit abhinav abhishek adarsh aditi aditya afzal ahmed aishwarya ajay ajit akash akbar
akhil akshay akshaya alok aman amar ambika amit amitabh amrita amruta anand ananya aniket anil anirudh anita anjali
anjana ankit ankita ankur anup anupama anuradha anusha aparna aravind archana arif arjun arnav arpita arun aruna
arvind asha ashish ashok ashwini asif aslam avinash ayesha ayush babita babu balaji balakrishna balram balu bhagya bharat
bharath bharathi bharati bhanu bharti bhaskar bhavana bhavani bhavya bhim bhupinder bhuvan bhuvana brijesh chaitanya
chandan chandrakala chandrasekhar charan chetan chinna chiranjeevi damodar darshan deepa deepak deepika
deepti devendra devi devika dhananjay dharmendra dhruv dilip dinesh divya durga eknath eswar farhan farooq fatima feroz
gaurav gautam gayatri geeta geetha girish gita gokul gopal gopi gopichand govind gowri gurpreet guru hanuman hardik
harini harish haritha harpreet harsh harsha harshad harshit harshita hema hemanth hemant himanshu hitesh hussain ibrahim
imran indira irfan ishaan ishita iqbal jagadeesh jagan jagdish jai jaya jayanthi jayanti jayesh jaswinder javed jitendra
jyothi jyoti kailash kalpana kalyan kalyani kamal kamala kanchana kanishka karan karthik kartik karuna kashif kaushik kavita
kavitha kavya keerthi keerthana keshav khalid kiran kishan kishore komal koteswara krishna krishnaveni krithika kunal
lakshman lakshmi lalit lalita lalitha lata latha lavanya laxman laxmi leela lokesh madan madhav madhavi madhu madhuri
mahendra mahesh mahima malathi malini mallesh mallikarjuna mamata mamatha manasa mangesh manish manisha manjula
manjunath manoj manohar maruthi meena meenakshi meera megha mehul mohamed mohammad mohammed mohan mohit mounika mukesh
mukund murali muralidhar murugan mustafa naga nagaraj nagarjuna nagendra nageswara nagesh namrata nandini naresh narasimha
narayan narayana narendra naseem naveen neelam neelima neeraj neha nikhil nikita nilesh nirmala nisha nitesh nithya nitin nitya
omkar padma padmaja padmavathi pallavi pankaj paramesh parvathi parvati pavan pavani pawan pooja poonam prabhakar
prabhu pradeep prakash pramod pranav pranitha prasad prasanna prashant prashanth pratap prateek prathima pratibha praveen
praveena preethi preeti prem priti priya priyanka puja pushpa raghav raghavendra raghu raghunath rahim rahul raja rajan rajani
rajendra rajesh rajeshwari rajeev rajiv rajkumar raju rakesh ramachandra ramadevi ramakrishna ramana ramesh rameshwar ramu
ranjana ranjit ranjith rashid rashmi ravali ravi ravinder ravindra rehman rekha renu renuka revathi riya rizwan rohan rohini
rohit roopa rukmini rupa sachin sadhana sagar sahil sai saleem salim salma samatha sameer sampath sandeep sandhya sangeeta sangeetha
sanjana sanjay sanjeev santosh santhosh sapna sarala saraswathi saraswati sarita saritha sarojini sasikala sateesh sathish satish
satya satyam satyanarayana saurabh savita savitha savitri shabana shailaja shakti shalini shankar shanta shanthi shanti sharad sharath
sharmila shashi sheela shekhar shilpa shiva shivani shobha shraddha shravan shreya shruthi shruti shubham shweta shyam
siddharth siddhartha sita sitaram sneha sohail somesh sonali soumya sowjanya sowmya sreedevi sreedhar sreekanth sreenivas
sreenivasulu sridevi sridhar srikanth srilatha srinivas srinivasa srinivasulu srinu srujana subba subbarao subhash
subramanyam sudha sudhakar sudheer sudhir sujata sujatha suman sumathi sumit sumitra sunanda sunil sunita sunitha suraj surekha surender
surendra suresh surya sushil sushma swapna swathi swati syed tanuja tanvi tarun tejaswi tirupathi trinadh tulasi tushar
uday uma umesh upendra urmila usha vaishnavi vamsi vamshi vandana vani varalakshmi varsha varun vasantha vasu vasudev
vasudha veena veera veeresh venkat venkata venkataramana venkatesh venkateswarlu venkateswara venu vidya vignesh vijay vijaya
vijayalakshmi vikas vikram vikrant vimala vinay vineeth vineet vinod vipin vipul virat vishal vishnu vishwanath vivek yadagiri
yamini yash yashoda yashwanth yogesh yousuf yusuf zakir zeenat
"""
_FAMILY: Final = """
achari acharya agarwal aggarwal agrawal ahuja ansari appa arora bajaj banerjee bansal basu bhat bhatia bhatt bhattacharya
biswas bose chakraborty chandra chatterjee chaturvedi chauhan chaudhary chaudhari chary choudhary choudhury chowdary chowdhury das
dasari desai deshmukh deshpande dixit dubey dutta dwivedi gandhi garg ghosh goel gokhale gound goud gowda goyal gupta
hegde iyengar iyer jadhav jain jha joshi kadam kapoor kapur kaur kesari khan khanna khatri kohli kothari kulkarni kumar kumari
kurian lal mahajan maheshwari malhotra mathur mehra mehta menon mishra misra mittal modi mukherjee murthy murthi naidu naik nair
nambiar narang nayak nayar oberoi pandey pandit patel pathak patil patnaik pawar pillai prajapati qureshi rai raj raju rana
ranganathan rani rao rathi rathod rathore rawat reddy roy sahu saini sarkar sastry sawant saxena sen seth sethi shah sharma
sheikh shaikh shetty shinde shukla siddiqui singh singhal sinha solanki soni srivastava subramaniam subramanian swamy tandon thakur
thomas tiwari trivedi tripathi upadhyay varghese varma verma vyas yadav yadava
"""
NAMES: Final = frozenset(re.findall(r"[a-z]+", _FIRST + _FAMILY))

__all__ = ["NAMES"]
